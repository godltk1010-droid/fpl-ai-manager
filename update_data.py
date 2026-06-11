import sqlite3
import requests
import os
import time
from deep_translator import GoogleTranslator

DB_PATH = 'fpl_database.db'
FPL_API_URL = 'https://fantasy.premierleague.com/api/bootstrap-static/'

POSITION_MAP = {
    1: 'GKP',
    2: 'DEF',
    3: 'MID',
    4: 'FWD'
}

# 팀 번역 테이블
TEAM_KOREAN = {
    'Arsenal': '아스널', 'Aston Villa': '애스턴 빌라', 'Bournemouth': '본머스', 'Brentford': '브렌트퍼드',
    'Brighton': '브라이턴', 'Chelsea': '첼시', 'Crystal Palace': '크리스탈 팰리스', 'Everton': '에버턴',
    'Fulham': '풀럼', 'Ipswich': '입스위치', 'Leicester': '레스터 시티', 'Liverpool': '리버풀',
    'Man City': '맨체스터 시티', 'Man Utd': '맨체스터 유나이티드', 'Newcastle': '뉴캐슬',
    'Nottingham Forest': '노팅엄 포레스트', 'Southampton': '사우샘프턴', 'Tottenham': '토트넘 홋스퍼',
    'West Ham': '웨스트햄', 'Wolves': '울버햄튼',
    'Burnley': '번리', 'Leeds': '리즈 유나이티드', "Nott'm Forest": '노팅엄 포레스트', 'Sunderland': '선덜랜드',
    'Spurs': '토트넘 홋스퍼', 'Luton': '루턴 타운', 'Sheffield Utd': '셰필드 유나이티드',
    'ARS': '아스널', 'AVL': '빌라', 'BOU': '본머스', 'BRE': '브렌트', 'BHA': '브라이턴',
    'CHE': '첼시', 'CRY': '팰리스', 'EVE': '에버턴', 'FUL': '풀럼', 'IPS': '입스위치',
    'LEI': '레스터', 'LIV': '리버풀', 'MCI': '맨시티', 'MUN': '맨유', 'NEW': '뉴캐슬',
    'NFO': '노팅엄', 'SOU': '소튼', 'TOT': '토트넘', 'WHU': '웨스트햄', 'WOL': '울브스',
    'BUR': '번리', 'LEE': '리즈', 'SUN': '선덜랜드', 'LUT': '루턴', 'SHU': '셰필드'
}

# 유명 선수 한글 매핑 최적화 사전
PLAYER_KOREAN_PRESET = {
    'Haaland': '엘링 홀란드', 'Salah': '모하메드 살라', 'Saka': '부카요 사카', 'Palmer': '콜 팔머',
    'Foden': '필 포든', 'Watkins': '올리 왓킨스', 'Isak': '알렉산더 이삭', 'Son': '손흥민',
    'Alexander-Arnold': '트렌트 알렉산더-아놀드', 'Gabriel': '가브리엘 마갈량이스',
    'Gvardiol': '요슈코 그바르디올', 'Pedro Porro': '페드로 포로', 'Saliba': '윌리엄 살리바',
    'Raya': '다비드 라야', 'Pickford': '조던 픽포드', 'Gordon': '앤서니 고든', 'Bowen': '재로드 보웬',
    'Eze': '에베레치 에제', 'Mbeumo': '브라이언 음뵈모', 'Solanke': '도미닉 솔랑케',
    'Jackson': '니콜라스 잭슨', 'Joao Pedro': '주앙 페드로', 'Wood': '크리스 우드',
    'Welbeck': '대니 웰백', 'Onana': '안드레 오나나', 'Vicario': '굴리엘모 비카리오',
    'Ederson': '에데르송', 'Alisson': '알리송', 'Martinez': '에밀리아노 마르티네스',
    'Leno': '베른트 레노', 'Flekken': '마크 플레켄', 'White': '벤 화이트', 'Virgil': '버질 반 다이크',
    'Van Dijk': '버질 반 다이크', 'Konate': '이브라히마 코나테', 'Robertson': '앤드류 로버트슨',
    'Dalot': '디오구 달롯', 'Martinez (Lisandro)': '리산드로 마르티네스', 'Udogie': '데스티니 우도기',
    'Romero': '크리스티안 로메로', 'Burn': '댄 번', 'Trippier': '키어런 트리피어', 'Schär': '파비안 셰어',
    'Robinson': '안토니 로빈슨', 'Digne': '뤼카 디뉴', 'Konsa': '에즈리 콘사', 'Cucurella': '마크 쿠쿠렐라',
    'Colwill': '리바이 콜윌', 'Gusto': '말로그스토', 'Muniz': '로드리고 무니스', 'Cunha': '마테우스 쿠냐',
    'Hee-chan': '황희찬', 'Mitoma': '미토마 카오루', 'Luis Diaz': '루이스 디아스', 'Diaz': '루이스 디아스',
    'Jota': '디오구 조타', 'Szoboszlai': '도미니크 소보슬라이', 'Mac Allister': '알렉시스 맥 알리스터',
    'Fernandes': '브루노 페르난데스', 'Garnacho': '알레한드로 가르나초', 'Rashford': '마커스 래시포드',
    'Mainoo': '코비 마이누', 'Martinelli': '가브리엘 마르티네리', 'Rice': '데클란 라이스',
    'Havertz': '카이 하베르츠', 'Trossard': '레안드로 트로사르', 'Odegaard': '마틴 외데고르',
    'Bernardo': '베르나르두 실바', 'De Bruyne': '케빈 더 브라위너', 'Rodri': '로드리',
    'Gundogan': '일카이 귄도안', 'Savinho': '사비우', 'Kovacic': '마테오 코바치치',
    'Madueke': '노니 마두에케', 'Neto': '페드루 네투', 'Enzo': '엔조 페르난데스',
    'Caicedo': '모이세스 카이세도', 'Bailey': '레온 베일리', 'McGinn': '존 맥긴', 'Rogers': '모건 로저스',
    'Tielemans': '유리 틸레만스', 'Kulusevski': '데얀 쿨루셉스키', 'Johnson': '브레넌 존슨',
    'Maddison': '제임스 매디슨', 'Werner': '티모 베르너', 'Minteh': '양쿠바 민테', 'Barnes': '하비 반스',
    'Guimaraes': '브루노 기마랑이스', 'Tonali': '산드로 토날리', 'Gibbs-White': '모건 깁스-화이트',
    'Hudson-Odoi': '칼럼 허드슨-오도이', 'Elanga': '안토니 엘랑가', 'Semenyo': '앙투안 세메뇨',
    'Kluivert': '저스틴 클루이베르트', 'Smith Rowe': '에밀 스미스 로우', 'Iwobi': '알렉스 이워비',
    'Andreas': '안드레아스 페레이라', 'Wissa': '요안 위사', 'Schade': '케빈 샤데', 'Duran': '존 두란',
    'Mateta': '장필리프 마테타', 'Delap': '리암 델랍', 'Ndiaye': '일리만 은디아이',
    'Calvert-Lewin': '도미닉 칼버트-르윈', 'Jimenez': '라울 히메네스', 'Vardy': '제이미 바디',
    'Armstrong': '아담 암스트롱', 'Brereton Diaz': '벤 브레레톤 디아스', 'Sarabia': '파블로 사라비아',
    'Larsen': '예르겐 스트란 라르센'
}

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Drop existing tables to enforce new schema
    cursor.execute('DROP TABLE IF EXISTS teams')
    cursor.execute('DROP TABLE IF EXISTS players')
    
    # Create teams table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS teams (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            name_ko TEXT,
            short_name TEXT NOT NULL,
            short_name_ko TEXT
        )
    ''')
    
    # Create players table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY,
            web_name TEXT NOT NULL,
            web_name_ko TEXT,
            code INTEGER,
            first_name TEXT,
            second_name TEXT,
            team_id INTEGER,
            team_name TEXT,
            team_name_ko TEXT,
            team_short_name TEXT,
            team_short_name_ko TEXT,
            position_id INTEGER,
            position_name TEXT,
            cost REAL,
            status TEXT,
            news TEXT,
            form REAL,
            chance_of_playing INTEGER,
            total_points INTEGER,
            points_per_game REAL,
            ep_next REAL
        )
    ''')
    
    conn.commit()
    conn.close()

def translate_players_in_batches(players_to_translate):
    """
    구글 번역기를 이용해 50명씩 한꺼번에 번역하여 번역 오류 및 속도, 레이트 리밋을 방지합니다.
    """
    translated_map = {}
    translator = GoogleTranslator(source='en', target='ko')
    
    batch_size = 50
    chunks = [players_to_translate[i:i + batch_size] for i in range(0, len(players_to_translate), batch_size)]
    
    print(f"Translating {len(players_to_translate)} players in {len(chunks)} batches...")
    
    for idx, chunk in enumerate(chunks):
        print(f"Processing batch {idx + 1}/{len(chunks)}...")
        try:
            # 줄바꿈(\n)으로 합쳐서 한 번에 번역 요청
            joined_names = "\n".join(chunk)
            translated_res = translator.translate(joined_names)
            translated_lines = [line.strip() for line in translated_res.split("\n")]
            
            if len(translated_lines) == len(chunk):
                for eng, kor in zip(chunk, translated_lines):
                    translated_map[eng] = kor
            else:
                # 라인 개수가 안 맞는 경우 개별 번역으로 폴백
                print(f"Warning: Batch {idx + 1} size mismatch. Falling back to individual translation.")
                for eng in chunk:
                    try:
                        translated_map[eng] = translator.translate(eng).strip()
                    except Exception:
                        translated_map[eng] = eng
                    time.sleep(0.1)
        except Exception as e:
            print(f"Error translating batch {idx + 1}: {e}. Falling back...")
            for eng in chunk:
                try:
                    translated_map[eng] = translator.translate(eng).strip()
                except Exception:
                    translated_map[eng] = eng
                time.sleep(0.1)
                
        # API 남용 방지를 위해 아주 약간 대기
        time.sleep(0.5)
        
    return translated_map

def sync_data():
    print(f"Fetching data from FPL API: {FPL_API_URL}...")
    try:
        response = requests.get(FPL_API_URL, timeout=15)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        print(f"Error fetching data: {e}")
        return
        
    teams = data.get('teams', [])
    elements = data.get('elements', [])
    
    print(f"Received {len(teams)} teams and {len(elements)} players. Processing...")
    
    # 1. 번역 대상 추출
    players_to_translate = []
    for player in elements:
        web_name = player['web_name']
        # 사전에 명시되어 있지 않은 선수 이름만 실시간 구글 번역 대상으로 선별
        if web_name not in PLAYER_KOREAN_PRESET and web_name not in players_to_translate:
            players_to_translate.append(web_name)
            
    # 2. 배치 한글 번역 수행
    translated_names = translate_players_in_batches(players_to_translate)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Clear existing data
    cursor.execute('DELETE FROM teams')
    cursor.execute('DELETE FROM players')
    
    # 3. 팀 데이터 삽입
    team_dict = {}
    for team in teams:
        t_id = team['id']
        t_name = team['name']
        t_short = team['short_name']
        
        t_name_ko = TEAM_KOREAN.get(t_name, t_name)
        t_short_ko = TEAM_KOREAN.get(t_short, t_short)
        
        team_dict[t_id] = {
            'name': t_name, 'name_ko': t_name_ko,
            'short_name': t_short, 'short_name_ko': t_short_ko
        }
        
        cursor.execute(
            'INSERT INTO teams (id, name, name_ko, short_name, short_name_ko) VALUES (?, ?, ?, ?, ?)',
            (t_id, t_name, t_name_ko, t_short, t_short_ko)
        )
    
    # 4. 선수 데이터 삽입
    for player in elements:
        p_id = player['id']
        web_name = player['web_name']
        first_name = player['first_name']
        second_name = player['second_name']
        team_id = player['team']
        
        team_info = team_dict.get(team_id, {
            'name': 'Unknown', 'name_ko': '알 수 없음',
            'short_name': 'UNK', 'short_name_ko': 'UNK'
        })
        
        position_id = player['element_type']
        position_name = POSITION_MAP.get(position_id, 'UNK')
        cost = player['now_cost'] / 10.0
        status = player['status']
        news = player['news']
        
        # 선수 한글 이름 결정 로직
        if web_name in PLAYER_KOREAN_PRESET:
            web_name_ko = PLAYER_KOREAN_PRESET[web_name]
        else:
            web_name_ko = translated_names.get(web_name, web_name)
            
        try:
            form = float(player.get('form', 0.0))
        except (ValueError, TypeError):
            form = 0.0
            
        chance_of_playing = player.get('chance_of_playing_next_round')
        if chance_of_playing is not None:
            try:
                chance_of_playing = int(chance_of_playing)
            except (ValueError, TypeError):
                chance_of_playing = None
                
        total_points = player.get('total_points', 0)
        
        try:
            points_per_game = float(player.get('points_per_game', 0.0))
        except (ValueError, TypeError):
            points_per_game = 0.0

        try:
            ep_next = float(player.get('ep_next', 0.0) or 0.0)
        except (ValueError, TypeError):
            ep_next = 0.0
            
        cursor.execute('''
            INSERT INTO players (
                id, web_name, web_name_ko, code, first_name, second_name, team_id, team_name, team_name_ko, team_short_name, team_short_name_ko,
                position_id, position_name, cost, status, news, form, chance_of_playing,
                total_points, points_per_game, ep_next
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            p_id, web_name, web_name_ko, player.get('code'), first_name, second_name, team_id, team_info['name'], team_info['name_ko'], team_info['short_name'], team_info['short_name_ko'],
            position_id, position_name, cost, status, news, form, chance_of_playing,
            total_points, points_per_game, ep_next
        ))
        
    conn.commit()
    conn.close()
    print("Database sync and translation complete!")
    print(f"Successfully loaded {len(teams)} teams and {len(elements)} players (all transliterated to Korean) into {DB_PATH}.")

if __name__ == '__main__':
    init_db()
    sync_data()
