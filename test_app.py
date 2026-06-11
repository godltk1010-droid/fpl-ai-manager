import unittest
import sqlite3
import os
import random
from app import optimize_lineup, recommend_transfers, fetch_players_by_ids, generate_mock_rival_squad, get_current_gameweek, calculate_expected_points, get_next_deadline_info

class TestFPLManager(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        cls.db_exists = os.path.exists('fpl_database.db')
        
    def test_database_connection(self):
        self.assertTrue(self.db_exists, "Database fpl_database.db must exist for tests. Run update_data.py first.")
        
    def test_lineup_optimization(self):
        if not self.db_exists:
            return
            
        conn = sqlite3.connect('fpl_database.db')
        conn.row_factory = sqlite3.Row
        
        gks = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'GKP' LIMIT 2").fetchall()]
        defs = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'DEF' LIMIT 5").fetchall()]
        mids = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'MID' LIMIT 5").fetchall()]
        fwds = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'FWD' LIMIT 3").fetchall()]
        conn.close()
        
        squad = gks + defs + mids + fwds
        self.assertEqual(len(squad), 15)
        
        result = optimize_lineup(squad)
        
        self.assertEqual(len(result['starting_11']), 11)
        self.assertEqual(len(result['bench']), 4)
        self.assertIsNotNone(result['captain'])
        self.assertIsNotNone(result['vice_captain'])
        
        gk_count = sum(1 for p in result['starting_11'] if p['position_name'] == 'GKP')
        self.assertEqual(gk_count, 1)
        
    def test_transfer_recommendations(self):
        if not self.db_exists:
            return
            
        conn = sqlite3.connect('fpl_database.db')
        conn.row_factory = sqlite3.Row
        gks = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'GKP' AND status = 'a' LIMIT 2").fetchall()]
        defs = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'DEF' AND status = 'a' LIMIT 5").fetchall()]
        mids = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'MID' AND status = 'a' LIMIT 4").fetchall()]
        fwds = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'FWD' AND status = 'a' LIMIT 3").fetchall()]
        
        injured_mid = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'MID' AND status != 'a' LIMIT 1").fetchall()]
        if injured_mid:
            mids.extend(injured_mid)
        else:
            mids.extend([dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'MID' LIMIT 1 OFFSET 4").fetchall()])
            
        conn.close()
        
        squad = gks + defs + mids + fwds
        recommendations = recommend_transfers(squad, 1.0)
        self.assertIsInstance(recommendations, list)

    def test_generate_mock_rival_squad(self):
        if not self.db_exists:
            return
            
        conn = sqlite3.connect('fpl_database.db')
        conn.row_factory = sqlite3.Row
        gks = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'GKP' LIMIT 2").fetchall()]
        defs = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'DEF' LIMIT 5").fetchall()]
        mids = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'MID' LIMIT 5").fetchall()]
        fwds = [dict(p) for p in conn.execute("SELECT * FROM players WHERE position_name = 'FWD' LIMIT 3").fetchall()]
        conn.close()
        
        user_squad = gks + defs + mids + fwds
        rival_squad = generate_mock_rival_squad(user_squad)
        
        self.assertEqual(len(rival_squad), 15, "Rival mock squad must have exactly 15 players.")
        
        # Check overlap
        user_ids = {p['id'] for p in user_squad}
        rival_ids = {p['id'] for p in rival_squad}
        shared_ids = user_ids.intersection(rival_ids)
        
        self.assertEqual(len(shared_ids), 9, "Rival mock squad must overlap with exactly 9 players (60%).")
        
        # Check positions count in rival squad
        gks_r = [p for p in rival_squad if p['position_name'] == 'GKP']
        defs_r = [p for p in rival_squad if p['position_name'] == 'DEF']
        mids_r = [p for p in rival_squad if p['position_name'] == 'MID']
        fwds_r = [p for p in rival_squad if p['position_name'] == 'FWD']
        
        self.assertEqual(len(gks_r), 2)
        self.assertEqual(len(defs_r), 5)
        self.assertEqual(len(mids_r), 5)
        self.assertEqual(len(fwds_r), 3)

    def test_get_current_gameweek(self):
        # Simply test that it returns an integer >= 1
        gw = get_current_gameweek()
        self.assertIsInstance(gw, int)
        self.assertTrue(gw >= 1)

    def test_get_next_deadline_info(self):
        info = get_next_deadline_info()
        self.assertIsInstance(info, dict)
        self.assertIn('name', info)
        self.assertIn('deadline_time', info)
        self.assertIsInstance(info['name'], str)
        if info['deadline_time'] is not None:
            self.assertIsInstance(info['deadline_time'], str)

    def test_api_sample_squad(self):
        from app import app
        client = app.test_client()
        
        # Test default (15-player squad)
        response = client.get('/api/sample-squad')
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertIn('player_ids', data)
        self.assertEqual(len(data['player_ids']), 15)
        
        # Test 3-4-3 formation (11-player squad)
        response = client.get('/api/sample-squad?formation=3-4-3')
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertIn('player_ids', data)
        self.assertEqual(len(data['player_ids']), 11)
        for p_id in data['player_ids']:
            self.assertIsInstance(p_id, int)

    def test_api_club_squad(self):
        from app import app
        client = app.test_client()
        
        if not self.db_exists:
            return
            
        # Get a valid team_id from the database
        conn = sqlite3.connect('fpl_database.db')
        team = conn.execute("SELECT id FROM teams LIMIT 1").fetchone()
        conn.close()
        
        self.assertIsNotNone(team, "Teams table must contain at least one team.")
        team_id = team[0]
        
        # Test with team_id and default 15-player squad
        response = client.get(f'/api/club-squad?team_id={team_id}')
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertIn('player_ids', data)
        self.assertEqual(len(data['player_ids']), 15)
        for p_id in data['player_ids']:
            self.assertIsInstance(p_id, int)
            
        # Test with team_id and 3-4-3 formation (11-player squad)
        response = client.get(f'/api/club-squad?team_id={team_id}&formation=3-4-3')
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertIn('player_ids', data)
        self.assertEqual(len(data['player_ids']), 11)


    def test_calculate_expected_points(self):
        # Create a mock starting XI
        starting_11 = [
            {'id': 1, 'ep_next': 4.5, 'position_name': 'GKP'},
            {'id': 2, 'ep_next': 3.0, 'position_name': 'DEF'},
            {'id': 3, 'ep_next': 2.5, 'position_name': 'DEF'},
            {'id': 4, 'ep_next': 5.0, 'position_name': 'DEF'},
            {'id': 5, 'ep_next': 6.0, 'position_name': 'MID'},
            {'id': 6, 'ep_next': 4.0, 'position_name': 'MID'},
            {'id': 7, 'ep_next': 3.5, 'position_name': 'MID'},
            {'id': 8, 'ep_next': 7.0, 'position_name': 'MID'},
            {'id': 9, 'ep_next': 5.5, 'position_name': 'FWD'},
            {'id': 10, 'ep_next': 8.0, 'position_name': 'FWD'},
            {'id': 11, 'ep_next': 2.0, 'position_name': 'FWD'},
        ]
        
        # Test calculation without captain (no double score)
        res_no_capt = calculate_expected_points(starting_11)
        expected_no_capt = sum(p['ep_next'] for p in starting_11)
        self.assertEqual(res_no_capt, expected_no_capt)
        
        # Test calculation with captain (player id 8, ep_next = 7.0)
        res_with_capt = calculate_expected_points(starting_11, captain_id=8)
        expected_with_capt = expected_no_capt + 7.0
        self.assertEqual(res_with_capt, expected_with_capt)

    def test_api_player_detail(self):
        from app import app
        client = app.test_client()
        
        if not self.db_exists:
            return
            
        # Get a valid player ID from the database
        conn = sqlite3.connect('fpl_database.db')
        player = conn.execute("SELECT id FROM players LIMIT 1").fetchone()
        conn.close()
        
        self.assertIsNotNone(player, "Players table must contain at least one player.")
        player_id = player[0]
        
        response = client.get(f'/api/player-detail?player_id={player_id}')
        self.assertEqual(response.status_code, 200)
        data = response.json
        
        self.assertIn('player', data)
        self.assertIn('live_buff', data)
        self.assertIn('fm_stats', data)
        self.assertIn('fixtures', data)
        
        self.assertEqual(data['player']['id'], player_id)
        self.assertEqual(len(data['fixtures']), 3, "Fixtures list must return exactly 3 entries (mocked or real).")
        self.assertIsInstance(data['live_buff'], bool)
        self.assertEqual(len(data['fm_stats']), 3, "FM stats list must return exactly 3 attributes.")
        for stat in data['fm_stats']:
            self.assertIn('name', stat)
            self.assertIn('value', stat)
            self.assertTrue(1 <= stat['value'] <= 20, "FM Stat values must be capped between 1 and 20.")


if __name__ == '__main__':
    unittest.main()
