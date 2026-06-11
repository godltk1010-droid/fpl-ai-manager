from flask import Flask, render_template, request, jsonify, redirect, url_for
import sqlite3
import os
import json
import requests
import random

app = Flask(__name__)
DB_PATH = 'fpl_database.db'

def translate_player(p):
    p_dict = dict(p)
    
    # 포지션 한글 표기 적용
    orig_pos = p_dict.get('position_name', 'UNK')
    pos_map = {'GKP': '골키퍼', 'DEF': '수비수', 'MID': '미드필더', 'FWD': '공격수'}
    p_dict['position_name_ko'] = pos_map.get(orig_pos, orig_pos)
    
    # 부상/출전 상태 한글 표기 적용
    orig_status = p_dict.get('status', 'a')
    status_map = {
        'a': '출전 가능',
        'i': '부상',
        'd': '부상 의심',
        's': '출전 정지',
        'n': '출전 불가',
        'u': '출전 불가'
    }
    p_dict['status_ko'] = status_map.get(orig_status, '알 수 없음')
    return p_dict

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# Helper to fetch all players from DB (sorted by team and name)
def fetch_all_players():
    if not os.path.exists(DB_PATH):
        return []
    conn = get_db_connection()
    players = conn.execute('''
        SELECT id, web_name, web_name_ko, code, team_name, team_name_ko, team_short_name, team_short_name_ko, position_name, cost, status, news, form, total_points, chance_of_playing, ep_next
        FROM players
        ORDER BY position_id ASC, team_name_ko ASC, web_name_ko ASC
    ''').fetchall()
    conn.close()
    return [translate_player(p) for p in players]

# Helper to fetch players by IDs
def fetch_players_by_ids(player_ids):
    if not player_ids or not os.path.exists(DB_PATH):
        return []
    conn = get_db_connection()
    placeholders = ','.join('?' for _ in player_ids)
    query = f'''
        SELECT id, web_name, web_name_ko, code, team_name, team_name_ko, team_short_name, team_short_name_ko, position_name, cost, status, news, form, total_points, chance_of_playing, ep_next
        FROM players
        WHERE id IN ({placeholders})
    '''
    players = conn.execute(query, player_ids).fetchall()
    conn.close()
    
    # Map back to a dict for easy lookup or keep in order of squad
    player_dict = {p['id']: translate_player(p) for p in players}
    # Return in the order of input player_ids if possible, or just the list
    return [player_dict[p_id] for p_id in player_ids if p_id in player_dict]

# Helper to calculate expected points of a starting lineup
def calculate_expected_points(starting_11, captain_id=None):
    total = 0.0
    for p in starting_11:
        ep = float(p.get('ep_next', 0.0) or 0.0)
        # Double the score if this is the captain
        if captain_id and p['id'] == captain_id:
            total += ep * 2
        else:
            total += ep
    return round(total, 1)

# Helper to find replacements
def find_best_replacements(position, max_cost, exclude_ids, limit=3):
    conn = get_db_connection()
    placeholders = ','.join('?' for _ in exclude_ids)
    query = f'''
        SELECT id, web_name, web_name_ko, code, team_name, team_name_ko, team_short_name, team_short_name_ko, position_name, cost, status, news, form, total_points, chance_of_playing, ep_next
        FROM players
        WHERE position_name = ?
          AND cost <= ?
          AND status = 'a'
          AND id NOT IN ({placeholders})
        ORDER BY form DESC, total_points DESC, cost ASC
        LIMIT ?
    '''
    params = [position, max_cost] + list(exclude_ids) + [limit]
    replacements = conn.execute(query, params).fetchall()
    conn.close()
    return [translate_player(r) for r in replacements]

# 1. AI 이적 추천 알고리즘
def recommend_transfers(squad_players, remaining_budget):
    squad_ids = [p['id'] for p in squad_players]
    recommendations = []
    
    weak_players = []
    for p in squad_players:
        is_injured = p['status'] != 'a'
        form_val = p['form']
        
        # 가중 점수: 부상자는 우선 방출 대상(매우 높음), 폼이 낮을수록 방출 우선순위 높임
        priority_score = 10.0 if is_injured else (5.0 - form_val)
        
        if is_injured or form_val < 3.0:
            weak_players.append({
                'player': p,
                'priority': priority_score,
                'is_injured': is_injured
            })
            
    weak_players.sort(key=lambda x: x['priority'], reverse=True)
    
    for candidate in weak_players[:4]:
        out_player = candidate['player']
        pos = out_player['position_name']
        cost_out = out_player['cost']
        
        max_budget = round(cost_out + remaining_budget, 1)
        replacements = find_best_replacements(pos, max_budget, squad_ids, limit=3)
        
        valid_replacements = []
        for rep in replacements:
            form_diff = round(rep['form'] - out_player['form'], 1)
            if form_diff > 0 or candidate['is_injured']:
                valid_replacements.append({
                    'player': rep,
                    'form_diff': form_diff,
                    'cost_diff': round(rep['cost'] - out_player['cost'], 1)
                })
        
        if valid_replacements:
            valid_replacements.sort(key=lambda x: x['form_diff'], reverse=True)
            recommendations.append({
                'player_out': out_player,
                'replacements': valid_replacements,
                'reason': "부상/출전 정지 상태" if candidate['is_injured'] else f"최근 Form 저조 ({out_player['form']})"
            })
            
    return recommendations

# 2. 특정 포메이션별 베스트 11 라인업 생성 헬퍼
def optimize_lineup_for_specific_formation(squad_players, d_count, m_count, f_count):
    gks = [p for p in squad_players if p['position_name'] == 'GKP']
    defs = [p for p in squad_players if p['position_name'] == 'DEF']
    mids = [p for p in squad_players if p['position_name'] == 'MID']
    fwds = [p for p in squad_players if p['position_name'] == 'FWD']
    
    # 1. 골키퍼 선정 (1명, Form 순)
    gks.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
    starting_gk = gks[0] if gks else None
    bench_gk = gks[1] if len(gks) > 1 else None
    
    # 필드 선수 정렬
    defs.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
    mids.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
    fwds.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
    
    # 포메이션 스펙 인원 부족 시 None 반환
    if len(defs) < d_count or len(mids) < m_count or len(fwds) < f_count:
        return None
        
    selected_defs = defs[:d_count]
    selected_mids = mids[:m_count]
    selected_fwds = fwds[:f_count]
    
    starting_11 = [starting_gk] + selected_defs + selected_mids + selected_fwds if starting_gk else selected_defs + selected_mids + selected_fwds
    
    # 주장 / 부주장 임명
    starting_11_sorted = sorted(starting_11, key=lambda x: (x['form'], x['total_points']), reverse=True)
    captain = starting_11_sorted[0] if starting_11_sorted else None
    vice_captain = starting_11_sorted[1] if len(starting_11_sorted) > 1 else None
    
    # 벤치 구성
    starting_ids = {p['id'] for p in starting_11}
    bench_outfield = [p for p in squad_players if p['id'] not in starting_ids and p['position_name'] != 'GKP']
    bench_outfield.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
    
    bench_list = []
    if bench_gk:
        bench_list.append(bench_gk)
    bench_list.extend(bench_outfield)
    
    total_form = sum(p['form'] for p in starting_11)
    
    return {
        'starting_11': starting_11,
        'bench': bench_list,
        'formation': f"{d_count}-{m_count}-{f_count}",
        'captain': captain,
        'vice_captain': vice_captain,
        'total_form': round(total_form, 1)
    }

# 3. FPL 포메이션 및 Best 11 라인업 최적화 알고리즘
def optimize_lineup(squad_players):
    valid_formations = [
        (3, 4, 3), (3, 5, 2), (4, 4, 2), (4, 3, 3),
        (4, 5, 1), (5, 3, 2), (5, 4, 1), (5, 2, 3)
    ]
    best_result = None
    best_score = -1
    
    for d, m, f in valid_formations:
        res = optimize_lineup_for_specific_formation(squad_players, d, m, f)
        if res and res['total_form'] > best_score:
            best_score = res['total_form']
            best_result = res
            
    return best_result

# 4. 현재 FPL Gameweek 조회
def get_current_gameweek():
    try:
        res = requests.get('https://fantasy.premierleague.com/api/bootstrap-static/', timeout=5)
        res.raise_for_status()
        data = res.json()
        for event in data.get('events', []):
            if event.get('is_current'):
                return event['id']
    except Exception as e:
        print(f"Error getting current gameweek: {e}")
    return 1  # 실패 시 기본값 GW 1

# 4-2. 차기 라운드 이적 마감 시간 조회
def get_next_deadline_info():
    try:
        res = requests.get('https://fantasy.premierleague.com/api/bootstrap-static/', timeout=5)
        res.raise_for_status()
        data = res.json()
        
        # 1. 다음 라운드(is_next=True) 찾기
        for event in data.get('events', []):
            if event.get('is_next'):
                return {
                    'name': event['name'],
                    'deadline_time': event['deadline_time']
                }
        
        # 2. 다음 라운드가 없으면 미래의 마감시간 중 가장 빠른 것 찾기
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        future_events = []
        for event in data.get('events', []):
            deadline_str = event.get('deadline_time')
            if deadline_str:
                dt = datetime.datetime.fromisoformat(deadline_str.replace('Z', '+00:00'))
                if dt > now:
                    future_events.append((dt, event))
        if future_events:
            future_events.sort(key=lambda x: x[0])
            next_event = future_events[0][1]
            return {
                'name': next_event['name'],
                'deadline_time': next_event['deadline_time']
            }
            
        # 3. 모두 과거면 현재/마지막 라운드 반환
        for event in data.get('events', []):
            if event.get('is_current'):
                return {
                    'name': event['name'],
                    'deadline_time': event['deadline_time']
                }
        if data.get('events'):
            last_event = data['events'][-1]
            return {
                'name': last_event['name'],
                'deadline_time': last_event['deadline_time']
            }
    except Exception as e:
        print(f"Error fetching deadline time: {e}")
    return {
        'name': '차기 라운드',
        'deadline_time': None
    }

# 5. 라이벌 스쿼드 모크 폴백 생성
def generate_mock_rival_squad(user_squad_players):
    # 60% 싱크로율을 위해 9명 랜덤 선택
    overlap_count = 9
    shared_players = random.sample(user_squad_players, min(len(user_squad_players), overlap_count))
    shared_ids = {p['id'] for p in shared_players}
    
    remaining_players = [p for p in user_squad_players if p['id'] not in shared_ids]
    rival_players = list(shared_players)
    rival_ids = {p['id'] for p in rival_players}
    
    all_db_players = fetch_all_players()
    user_ids = {p['id'] for p in user_squad_players}
    
    for p_out in remaining_players:
        pos = p_out['position_name']
        # 동일 포지션 중 유저 스쿼드에 없고 라이벌에도 미등록된 건강한 대체 선수 찾기
        candidates = [
            p for p in all_db_players
            if p['position_name'] == pos
              and p['id'] not in user_ids
              and p['id'] not in rival_ids
              and p['status'] == 'a'
        ]
        
        if candidates:
            # Form 점수 순으로 정렬
            candidates.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
            chosen = candidates[0]
            rival_players.append(chosen)
            rival_ids.add(chosen['id'])
        else:
            # 대체 가능한 후보군이 없는 경우 본인 스쿼드 선수 유지
            rival_players.append(p_out)
            rival_ids.add(p_out['id'])
            
    return rival_players

@app.route('/')
def index():
    players = fetch_all_players()
    db_empty = len(players) == 0
    
    categorized_players = {
        'GKP': [p for p in players if p['position_name'] == 'GKP'],
        'DEF': [p for p in players if p['position_name'] == 'DEF'],
        'MID': [p for p in players if p['position_name'] == 'MID'],
        'FWD': [p for p in players if p['position_name'] == 'FWD']
    }
    
    teams = []
    if not db_empty:
        conn = get_db_connection()
        teams = conn.execute("SELECT id, name, name_ko, short_name, short_name_ko FROM teams ORDER BY name_ko ASC").fetchall()
        conn.close()
        teams = [dict(t) for t in teams]
        
    return render_template('form.html', 
                           categorized_players=categorized_players, 
                           db_empty=db_empty,
                           teams=teams)

@app.route('/dashboard', methods=['POST'])
def dashboard():
    player_ids = []
    for key in request.form:
        if key.startswith('player_'):
            try:
                p_id = int(request.form[key])
                player_ids.append(p_id)
            except ValueError:
                pass
                
    try:
        remaining_budget = float(request.form.get('budget', 0.5))
    except ValueError:
        remaining_budget = 0.5
        
    if len(player_ids) < 11:
        return redirect(url_for('index'))
        
    squad_players = fetch_players_by_ids(player_ids)
    
    if len(squad_players) < 15:
        return "선수 데이터를 가져오는 과정에서 오류가 발생했습니다. DB 동기화 상태를 확인해 주세요.", 400
        
    # AI 최적화 라인업 구하기
    lineup_result = optimize_lineup(squad_players)
    
    # 가능한 모든 포메이션별 라인업 계산
    all_formations = {}
    valid_formations = [(3, 4, 3), (3, 5, 2), (4, 4, 2), (4, 3, 3), (4, 5, 1), (5, 3, 2), (5, 4, 1), (5, 2, 3)]
    for d, m, f in valid_formations:
        f_str = f"{d}-{m}-{f}"
        res = optimize_lineup_for_specific_formation(squad_players, d, m, f)
        if res:
            all_formations[f_str] = {
                'starting_11': res['starting_11'],
                'bench': res['bench'],
                'formation': res['formation'],
                'captain': res['captain'],
                'vice_captain': res['vice_captain'],
                'total_form': res['total_form']
            }
            
    # AI 최적 포메이션을 'AI' 키로 할당
    if lineup_result:
        all_formations['AI'] = {
            'starting_11': lineup_result['starting_11'],
            'bench': lineup_result['bench'],
            'formation': lineup_result['formation'] + " (AI 최적)",
            'captain': lineup_result['captain'],
            'vice_captain': lineup_result['vice_captain'],
            'total_form': lineup_result['total_form']
        }
        
    # 총 스쿼드 가치 계산
    squad_value = round(sum(p['cost'] for p in squad_players), 1)
    
    # 이적 추천 수행
    transfer_recommendations = recommend_transfers(squad_players, remaining_budget)
    
    # --- 라이벌 스파이 분석 로직 시작 ---
    rival_id = request.form.get('rival_id')
    rival_data = None
    
    if rival_id:
        rival_players = []
        gw = get_current_gameweek()
        
        try:
            rival_entry_id = int(rival_id.strip())
            url = f"https://fantasy.premierleague.com/api/entry/{rival_entry_id}/event/{gw}/picks/"
            res = requests.get(url, timeout=5)
            if res.status_code == 200:
                picks = res.json().get('picks', [])
                rival_p_ids = [pick['element'] for pick in picks]
                if len(rival_p_ids) == 15:
                    rival_players = fetch_players_by_ids(rival_p_ids)
            
            if not rival_players:
                raise Exception("API returned empty picks")
        except Exception as e:
            print(f"Rival FPL API query failed, falling back to mock: {e}")
            rival_players = generate_mock_rival_squad(squad_players)
            
        # 스쿼드 대조
        user_set = {p['id'] for p in squad_players}
        rival_set = {p['id'] for p in rival_players}
        
        shared_ids = user_set.intersection(rival_set)
        overlap_pct = int(len(shared_ids) / 15 * 100)
        
        user_diffs = [p for p in squad_players if p['id'] not in rival_set]
        rival_diffs = [p for p in rival_players if p['id'] not in user_set]
        
        # Form 점수 기준으로 차별화 선수 정렬
        user_diffs.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
        rival_diffs.sort(key=lambda x: (x['form'], x['total_points']), reverse=True)
        
        # AI 코멘트 동적 생성
        best_user_diff = user_diffs[0]['web_name_ko'] if user_diffs else "차별화 선수"
        cheap_defs = [p for p in rival_players if p['position_name'] == 'DEF' and p['cost'] <= 4.5]
        
        user_total_form = sum(p['form'] for p in squad_players)
        rival_total_form = sum(p['form'] for p in rival_players)
        form_diff = round(user_total_form - rival_total_form, 1)
        
        if len(cheap_defs) >= 2:
            comment = f"이번 주 팁: 라이벌은 수비진에 $4.5M 이하 가성비 선수가 {len(cheap_defs)}명이나 포진해 있어 실점 위험이 큽니다. 당신의 핵심 차별화 카드인 {best_user_diff} 선수의 활약 여부에 따라 이번 라운드 미니리그 승패가 갈릴 것입니다!"
        elif form_diff > 3.0:
            comment = f"이번 주 팁: 당신의 스쿼드 평균 Form 점수 합계({round(user_total_form, 1)})가 라이벌({round(rival_total_form, 1)})보다 {form_diff}점 더 높습니다! 라이벌이 보유하지 못한 당신만의 비장의 무기 {best_user_diff} 카드를 앞세워 격차를 벌려 보세요."
        elif form_diff < -3.0:
            comment = f"이번 주 팁: 최근 라이벌 스쿼드의 전반적인 흐름이 더 기세등등합니다 (최근 Form 합계 {round(rival_total_form, 1)} vs {round(user_total_form, 1)}). 라이벌의 공세를 카운터 치기 위해 당신의 조커 카드 {best_user_diff}의 대폭발이 필요한 시점입니다."
        else:
            comment = f"이번 주 팁: 두 감독의 스쿼드 싱크로율이 {overlap_pct}%에 달하는 팽팽한 대결입니다. 결국 라이벌은 보유하지 않은 {best_user_diff}와 같은 차별화 선수들의 '단 한 방'이 이번 주 매치업의 확실한 승부처가 될 것입니다!"
            
        rival_data = {
            'rival_id': rival_id,
            'overlap_pct': overlap_pct,
            'shared_count': len(shared_ids),
            'user_diffs': user_diffs,
            'rival_diffs': rival_diffs,
            'comment': comment,
            'rival_players': rival_players
        }
    # --- 라이벌 스파이 분석 로직 끝 ---
    
    expected_points = 0.0
    if lineup_result and lineup_result['starting_11']:
        captain_id = lineup_result['captain']['id'] if lineup_result['captain'] else None
        expected_points = calculate_expected_points(lineup_result['starting_11'], captain_id)

    deadline_info = get_next_deadline_info()

    return render_template('dashboard.html',
                           squad_players=squad_players,
                           starting_11=lineup_result['starting_11'] if lineup_result else [],
                           bench=lineup_result['bench'] if lineup_result else [],
                           formation=lineup_result['formation'] if lineup_result else 'N/A',
                           captain=lineup_result['captain'] if lineup_result else None,
                           vice_captain=lineup_result['vice_captain'] if lineup_result else None,
                           transfer_recommendations=transfer_recommendations,
                           remaining_budget=remaining_budget,
                           squad_value=squad_value,
                           expected_points=expected_points,
                           all_formations_json=json.dumps(all_formations),
                           rival_id=rival_id,
                           rival_data=rival_data,
                           deadline_info=deadline_info)

@app.route('/api/sample-squad')
def api_sample_squad():
    formation = request.args.get('formation', '15')
    
    if formation == '15':
        req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
    else:
        try:
            parts = [int(x) for x in formation.split('-')]
            if len(parts) == 3:
                req = {'GKP': 1, 'DEF': parts[0], 'MID': parts[1], 'FWD': parts[2]}
            else:
                req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
        except Exception:
            req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
            
    conn = get_db_connection()
    result_ids = []
    
    for pos, count in req.items():
        pool_size = max(count * 3, 10)
        players = conn.execute('''
            SELECT id FROM players
            WHERE position_name = ? AND status = 'a'
            ORDER BY form DESC, total_points DESC
            LIMIT ?
        ''', (pos, pool_size)).fetchall()
        
        player_ids = [p['id'] for p in players]
        if len(player_ids) >= count:
            selected = random.sample(player_ids, count)
        else:
            selected = player_ids
            
        result_ids.extend(selected)
        
    conn.close()
    return jsonify({'player_ids': result_ids})

def fill_squad_by_club(team_id, formation='15', remaining_budget=0.5):
    if formation == '15':
        req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
    else:
        try:
            parts = [int(x) for x in formation.split('-')]
            if len(parts) == 3:
                req = {'GKP': 1, 'DEF': parts[0], 'MID': parts[1], 'FWD': parts[2]}
            else:
                req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
        except Exception:
            req = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
            
    conn = get_db_connection()
    
    # Get active players from selected club
    club_players = conn.execute('''
        SELECT id, position_name, cost, form, total_points FROM players
        WHERE team_id = ? AND status = 'a'
        ORDER BY form DESC, total_points DESC, cost ASC
    ''', (team_id,)).fetchall()
    
    # Get active players from other clubs
    other_players = conn.execute('''
        SELECT id, position_name, cost, form, total_points FROM players
        WHERE team_id != ? AND status = 'a'
        ORDER BY form DESC, total_points DESC, cost ASC
    ''', (team_id,)).fetchall()
    
    conn.close()
    
    club_by_pos = {'GKP': [], 'DEF': [], 'MID': [], 'FWD': []}
    for p in club_players:
        club_by_pos[p['position_name']].append(dict(p))
        
    other_by_pos = {'GKP': [], 'DEF': [], 'MID': [], 'FWD': []}
    for p in other_players:
        other_by_pos[p['position_name']].append(dict(p))
        
    selected_players = []
    
    # 1. Pick club players first, then fill with others
    for pos, count in req.items():
        pos_selected = []
        pos_selected.extend(club_by_pos[pos][:count])
        needed = count - len(pos_selected)
        if needed > 0:
            pos_selected.extend(other_by_pos[pos][:needed])
        selected_players.extend(pos_selected)
        
    # 2. Budget correction
    max_squad_value = round(100.0 - remaining_budget, 1)
    
    def get_total_cost(players_list):
        return sum(p['cost'] for p in players_list)
        
    iterations = 0
    while get_total_cost(selected_players) > max_squad_value and iterations < 50:
        iterations += 1
        # Sort current selection: most expensive first
        selected_players.sort(key=lambda x: (-x['cost'], x['form']))
        
        replaced = False
        for i, p_to_replace in enumerate(selected_players):
            pos = p_to_replace['position_name']
            current_ids = {x['id'] for x in selected_players}
            
            # Candidates are healthy players of the same position, sorted by cost ASC (cheapest first)
            all_candidates = club_by_pos[pos] + other_by_pos[pos]
            candidates = [c for c in all_candidates if c['id'] not in current_ids and c['cost'] < p_to_replace['cost']]
            candidates.sort(key=lambda x: (x['cost'], -x['form']))
            
            if candidates:
                selected_players[i] = candidates[0]
                replaced = True
                break
                
        if not replaced:
            break
            
    return [p['id'] for p in selected_players]

@app.route('/api/club-squad')
def api_club_squad():
    team_id_str = request.args.get('team_id')
    formation = request.args.get('formation', '15')
    try:
        budget = float(request.args.get('budget', 0.5))
    except ValueError:
        budget = 0.5
        
    if not team_id_str:
        return jsonify({'error': 'team_id is required'}), 400
        
    try:
        team_id = int(team_id_str)
    except ValueError:
        return jsonify({'error': 'Invalid team_id'}), 400
        
    player_ids = fill_squad_by_club(team_id, formation, budget)
    return jsonify({'player_ids': player_ids})

@app.route('/api/player-detail')
def api_player_detail():
    player_id_str = request.args.get('player_id')
    if not player_id_str:
        return jsonify({'error': 'player_id is required'}), 400
    try:
        player_id = int(player_id_str)
    except ValueError:
        return jsonify({'error': 'Invalid player_id'}), 400
        
    conn = get_db_connection()
    player_row = conn.execute('''
        SELECT id, web_name, web_name_ko, code, team_name, team_name_ko, team_short_name, team_short_name_ko, position_name, cost, status, news, form, total_points, chance_of_playing, ep_next, team_id
        FROM players
        WHERE id = ?
    ''', (player_id,)).fetchone()
    
    if not player_row:
        conn.close()
        return jsonify({'error': 'Player not found'}), 404
        
    player = translate_player(player_row)
    
    # Query all teams for mock fixtures if needed
    teams_rows = conn.execute("SELECT id, name_ko FROM teams").fetchall()
    team_map = {t['id']: t['name_ko'] for t in teams_rows}
    conn.close()
    
    # Fetch data from FPL element-summary API
    url = f"https://fantasy.premierleague.com/api/element-summary/{player_id}/"
    fixtures = []
    history = []
    try:
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            summary_data = res.json()
            fixtures = summary_data.get('fixtures', [])
            history = summary_data.get('history', [])
    except Exception as e:
        print(f"Error calling element-summary API: {e}")
        
    # Calculate Live Buff based on last match in history
    goals_scored = 0
    assists = 0
    last_points = 0
    live_buff = False
    
    if history:
        last_match = history[-1]
        goals_scored = last_match.get('goals_scored', 0) or 0
        assists = last_match.get('assists', 0) or 0
        last_points = last_match.get('total_points', 0) or 0
        if goals_scored > 0 or assists > 0 or last_points >= 6:
            live_buff = True
    else:
        # Fallback to Form
        if (player.get('form') or 0) >= 5.0:
            live_buff = True
            
    # Calculate Virtual FM Stats
    pos = player['position_name']
    form_val = player.get('form', 0.0) or 0.0
    
    if pos == 'GKP':
        base_stats = {'반사신경': 12, '핸들링': 11, '공중볼 장악': 12}
    elif pos == 'DEF':
        base_stats = {'태클': 13, '위치 선정': 12, '일대일 마크': 12}
    elif pos == 'MID':
        base_stats = {'패스': 14, '시야': 13, '드리블': 12}
    else:  # FWD
        base_stats = {'골 결정력': 14, '침착성': 13, '공간 침투': 13}
        
    # Form modifier
    modifier = 0
    if form_val >= 6.0:
        modifier = 3
    elif form_val >= 4.0:
        modifier = 1
    elif form_val < 2.0:
        modifier = -2
        
    # Live buff modifier (+2 to all stats)
    if live_buff:
        modifier += 2
        
    fm_stats = []
    for attr, val in base_stats.items():
        modified_val = max(1, min(20, val + modifier))
        fm_stats.append({
            'name': attr,
            'value': modified_val,
            'base': val
        })
        
    # Next 3 Fixtures & FDR
    next_3 = []
    if fixtures:
        for f in fixtures[:3]:
            opp_id = f['opponent']
            opp_name = team_map.get(opp_id, '알 수 없는 팀')
            home_away = '홈' if f['is_home'] else '원정'
            next_3.append({
                'opponent_name': opp_name,
                'home_away': home_away,
                'difficulty': f['difficulty'],
                'mock': False
            })
    else:
        # Season off mock fixtures
        import random
        own_team_id = player.get('team_id')
        other_teams = [t for t in teams_rows if t['id'] != own_team_id]
        if len(other_teams) >= 3:
            selected_opp = random.sample(other_teams, 3)
        else:
            selected_opp = other_teams
            
        for opp in selected_opp:
            is_home = random.choice([True, False])
            home_away = '홈' if is_home else '원정'
            next_3.append({
                'opponent_name': opp['name_ko'],
                'home_away': home_away,
                'difficulty': random.choice([2, 3, 4, 5]),
                'mock': True
            })
            
    return jsonify({
        'player': {
            'id': player['id'],
            'web_name_ko': player['web_name_ko'],
            'code': player['code'],
            'team_name_ko': player['team_name_ko'],
            'team_short_name_ko': player['team_short_name_ko'],
            'position_name_ko': player['position_name_ko'],
            'cost': player['cost'],
            'status_ko': player['status_ko'],
            'form': player['form'],
            'total_points': player['total_points'],
            'chance_of_playing': player['chance_of_playing'] if player['chance_of_playing'] is not None else 100
        },
        'live_buff': live_buff,
        'fm_stats': fm_stats,
        'fixtures': next_3
    })

@app.route('/api/sync', methods=['POST'])
def api_sync():
    try:
        import subprocess
        import sys
        python_exe = sys.executable
        result = subprocess.run([python_exe, 'update_data.py'], capture_output=True, text=True, check=True)
        return jsonify({'success': True, 'output': result.stdout})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
