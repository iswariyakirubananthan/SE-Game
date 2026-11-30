"""
test_app.py - Comprehensive Automated Test Suite
================================================
Validates all 10 modules and the 4 academic themes:
  - Theme A: Version Control (Can be run in CI/CD pipeline)
  - Theme B: Interoperability (API service parsing and fallback)
  - Theme C: Event responses (game submit, timeout, scoring)
  - Theme D: Virtual Identity (Registration, hashing, session cookies, route protection)
"""

import unittest
import os
import tempfile
import base64
from unittest.mock import patch
from app import create_app
import database
from models.user import UserModel
from models.score import ScoreModel
from services.banana_service import BananaApiService, FALLBACK_PUZZLES


class BananaQuestTestCase(unittest.TestCase):
    def setUp(self):
        """Set up an isolated test database and test Flask client."""
        self.db_fd, self.db_path = tempfile.mkstemp()
        database.DATABASE_PATH = self.db_path

        self.app = create_app({
            'TESTING': True,
            'SECRET_KEY': 'test-secret-key-12345',
            'WTF_CSRF_ENABLED': False
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            database.init_db()

    def tearDown(self):
        """Clean up temporary test database."""
        os.close(self.db_fd)
        os.unlink(self.db_path)

    # -------------------------------------------------------------
    # Module 1: Home Page Tests
    # -------------------------------------------------------------
    def test_home_page_loads(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Chimp', response.data)
        self.assertIn(b'Logic', response.data)

    # -------------------------------------------------------------
    # Theme B: Interoperability (Banana Game API Service & Fallback)
    # -------------------------------------------------------------
    def test_banana_api_mocked_success(self):
        """Verifies successful parsing of University Banana API response."""
        mock_response = unittest.mock.MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "question": "https://www.sanfoh.com/uob/banana/data/test123n45.png",
            "solution": 7
        }

        with patch('services.banana_service.requests.get', return_value=mock_response):
            puzzle = BananaApiService.fetch_puzzle()
            self.assertEqual(puzzle['solution'], 7)
            self.assertEqual(puzzle['question'], "https://www.sanfoh.com/uob/banana/data/test123n45.png")
            self.assertFalse(puzzle['is_fallback'])

    def test_banana_api_fallback_on_network_failure(self):
        """Verifies graceful degradation to verified fallback puzzles on network error."""
        import requests
        with patch('services.banana_service.requests.get', side_effect=requests.exceptions.ConnectionError("Offline")):
            puzzle = BananaApiService.fetch_puzzle()
            self.assertTrue(puzzle['is_fallback'])
            self.assertIsInstance(puzzle['solution'], int)
            self.assertTrue(puzzle['question'].startswith('https://www.sanfoh.com/'))

    # -------------------------------------------------------------
    # Module 2 & 3: Registration, Password Hashing & Login (Theme D)
    # -------------------------------------------------------------
    def test_user_registration_and_duplicate_check(self):
        # Register user 1
        res = self.client.post('/register', data={
            'username': 'player1',
            'email': 'player1@test.com',
            'password': 'password123',
            'confirm_password': 'password123'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Registration successful', res.data)

        # Check Werkzeug password hashing
        with self.app.app_context():
            u = UserModel.get_by_email('player1@test.com')
            self.assertIsNotNone(u)
            self.assertNotEqual(u['password_hash'], 'password123')
            self.assertTrue(UserModel.verify_password(u['password_hash'], 'password123'))

        # Duplicate email test
        res_dup = self.client.post('/register', data={
            'username': 'player2',
            'email': 'player1@test.com',
            'password': 'password123',
            'confirm_password': 'password123'
        }, follow_redirects=True)
        self.assertIn(b'already exists', res_dup.data)

    def test_login_and_session_cookies(self):
        # Register first
        self.client.post('/register', data={
            'username': 'gamer',
            'email': 'gamer@test.com',
            'password': 'pass123456',
            'confirm_password': 'pass123456'
        })

        # 1. Login with wrong password first
        res_wrong = self.client.post('/login', data={
            'email': 'gamer@test.com',
            'password': 'wrongpassword'
        }, follow_redirects=True)
        self.assertIn(b'Invalid email or password', res_wrong.data)

        # 2. Login with correct password
        res = self.client.post('/login', data={
            'email': 'gamer@test.com',
            'password': 'pass123456'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'gamer', res.data)
        self.assertIn(b'Highest Score', res.data)

    def test_google_sign_in_flow(self):
        """Validates instant Google sign-in and user provisioning."""
        res = self.client.get('/google-login?email=student.uob@gmail.com&name=Bedfordshire Gamer', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Successfully signed in with Google', res.data)
        self.assertIn(b'Bedfordshire', res.data)

        # Verify Google virtual identity in session
        with self.client.session_transaction() as sess:
            self.assertIn('user_id', sess)
            self.assertEqual(sess.get('auth_provider'), 'google')

    def test_email_mfa_enrollment_and_login(self):
        self.client.post('/register', data={
            'username': 'email_mfa_player',
            'email': 'email_mfa@test.com',
            'password': 'password123',
            'confirm_password': 'password123'
        })
        self.client.post('/login', data={
            'email': 'email_mfa@test.com',
            'password': 'password123'
        })

        sent_codes = []
        with patch(
                'routes.auth.send_email_otp',
                side_effect=lambda email, code: sent_codes.append((email, code))):
            setup_response = self.client.get('/mfa/setup')
            self.assertEqual(setup_response.status_code, 200)
            self.assertIn(b'email_mfa@test.com', setup_response.data)
            self.assertEqual(sent_codes[-1][0], 'email_mfa@test.com')

            enable_response = self.client.post('/mfa/setup', data={
                'code': sent_codes[-1][1]
            }, follow_redirects=True)
            self.assertEqual(enable_response.status_code, 200)
            self.assertIn(b'Email verification is enabled', enable_response.data)

            self.client.get('/logout')
            login_response = self.client.post('/login', data={
                'email': 'email_mfa@test.com',
                'password': 'password123'
            })
            self.assertEqual(login_response.status_code, 302)
            self.assertIn('/mfa/verify', login_response.headers['Location'])
            self.assertEqual(sent_codes[-1][0], 'email_mfa@test.com')
            with self.client.session_transaction() as sess:
                self.assertNotIn('user_id', sess)
                self.assertIn('mfa_pending_user_id', sess)

            wrong_code = '000000' if sent_codes[-1][1] != '000000' else '000001'
            invalid_response = self.client.post('/mfa/verify', data={'code': wrong_code})
            self.assertEqual(invalid_response.status_code, 200)
            self.assertIn(b'Invalid or expired email code', invalid_response.data)
            with self.client.session_transaction() as sess:
                self.assertNotIn('user_id', sess)

            verify_response = self.client.post('/mfa/verify', data={
                'code': sent_codes[-1][1]
            }, follow_redirects=True)
            self.assertEqual(verify_response.status_code, 200)
            self.assertIn(b'Highest Score', verify_response.data)

            self.client.get('/logout')
            google_response = self.client.get(
                '/google-login?email=email_mfa@test.com',
                follow_redirects=True
            )
            self.assertEqual(google_response.status_code, 200)
            self.assertIn(b'Verify Your', google_response.data)
            with self.client.session_transaction() as sess:
                self.assertNotIn('user_id', sess)
                self.assertEqual(sess.get('mfa_pending_provider'), 'google')

            google_verify = self.client.post('/mfa/verify', data={
                'code': sent_codes[-1][1]
            }, follow_redirects=True)
            self.assertEqual(google_verify.status_code, 200)
            with self.client.session_transaction() as sess:
                self.assertEqual(sess.get('auth_provider'), 'google')

    # -------------------------------------------------------------
    # Module 4: Route Protection (Virtual Identity)
    # -------------------------------------------------------------
    def test_unauthenticated_protected_route_redirection(self):
        res = self.client.get('/dashboard', follow_redirects=True)
        self.assertIn(b'Please log in to access this area', res.data)

        res_game = self.client.get('/game/play', follow_redirects=True)
        self.assertIn(b'Please log in to access this area', res_game.data)

    # -------------------------------------------------------------
    # Module 5 & 6: Game Engine, Difficulty & Security
    # -------------------------------------------------------------
    def test_difficulty_configurations(self):
        with self.client:
            # Register & log in
            self.client.post('/register', data={
                'username': 'tester',
                'email': 'tester@test.com',
                'password': 'password123',
                'confirm_password': 'password123'
            })
            self.client.post('/login', data={'email': 'tester@test.com', 'password': 'password123'})

            # Start Easy Game
            res = self.client.post('/game/api/start', json={'difficulty': 'easy'})
            data = res.get_json()
            self.assertEqual(data['status'], 'success')
            self.assertEqual(data['time_limit'], 60)
            self.assertEqual(data['lives'], 3)
            self.assertEqual(data['points_per_correct'], 10)
            # CRITICAL SECURITY CHECK: Solution must NEVER be in response JSON!
            self.assertNotIn('solution', data)
            self.assertNotIn('current_solution', data)

            # Start Hard Game
            res_hard = self.client.post('/game/api/start', json={'difficulty': 'hard'})
            data_hard = res_hard.get_json()
            self.assertEqual(data_hard['time_limit'], 25)
            self.assertEqual(data_hard['lives'], 2)
            self.assertEqual(data_hard['points_per_correct'], 30)

    def test_answer_submission_and_score_evaluation(self):
        with self.client:
            # Login
            self.client.post('/register', data={
                'username': 'player_eval',
                'email': 'eval@test.com',
                'password': 'password123',
                'confirm_password': 'password123'
            })
            self.client.post('/login', data={'email': 'eval@test.com', 'password': 'password123'})

            # Start Medium game
            self.client.post('/game/api/start', json={'difficulty': 'medium'})

            with self.client.session_transaction() as sess:
                # Force known secret solution in backend session for deterministic test
                sess['game_state']['current_solution'] = 7

            # Submit Correct Answer (7)
            res_correct = self.client.post('/game/api/submit', json={'answer': 7})
            data_correct = res_correct.get_json()
            self.assertEqual(data_correct['status'], 'correct')
            self.assertEqual(data_correct['score'], 20)
            self.assertEqual(data_correct['lives'], 3)

            # Submit Wrong Answer
            with self.client.session_transaction() as sess:
                sess['game_state']['current_solution'] = 5

            res_wrong = self.client.post('/game/api/submit', json={'answer': 9})
            data_wrong = res_wrong.get_json()
            self.assertEqual(data_wrong['status'], 'wrong')
            self.assertEqual(data_wrong['lives'], 2)

    # -------------------------------------------------------------
    # Module 7 & 8: Game Over, Score Persistence & Leaderboard
    # -------------------------------------------------------------
    def test_game_over_saves_score_to_leaderboard(self):
        with self.client:
            self.client.post('/register', data={
                'username': 'champion',
                'email': 'champ@test.com',
                'password': 'password123',
                'confirm_password': 'password123'
            })
            self.client.post('/login', data={'email': 'champ@test.com', 'password': 'password123'})

            self.client.post('/game/api/start', json={'difficulty': 'easy'})

            with self.client.session_transaction() as sess:
                # 1 life left, score is 50, correct solution is 4
                sess['game_state']['lives'] = 1
                sess['game_state']['score'] = 50
                sess['game_state']['current_solution'] = 4

            # Submit wrong answer (0) to lose last life
            res_over = self.client.post('/game/api/submit', json={'answer': 0})
            data_over = res_over.get_json()
            self.assertEqual(data_over['status'], 'game_over')
            self.assertEqual(data_over['final_score'], 50)
            self.assertEqual(data_over['lives'], 0)

            # Check that score was persisted to SQLite database and shows on leaderboard
            leaderboard_res = self.client.get('/leaderboard')
            self.assertEqual(leaderboard_res.status_code, 200)
            self.assertIn(b'champion', leaderboard_res.data)
            self.assertIn(b'50 pts', leaderboard_res.data)

    # -------------------------------------------------------------
    # Module 10: Logout Clears Session
    # -------------------------------------------------------------
    def test_logout(self):
        with self.client:
            self.client.post('/register', data={
                'username': 'logout_user',
                'email': 'logout@test.com',
                'password': 'password123',
                'confirm_password': 'password123'
            })
            self.client.post('/login', data={'email': 'logout@test.com', 'password': 'password123'})

            res_logout = self.client.get('/logout', follow_redirects=True)
            self.assertEqual(res_logout.status_code, 200)
            self.assertIn(b'successfully logged out', res_logout.data)

            # Verify session is empty
            with self.client.session_transaction() as sess:
                self.assertNotIn('user_id', sess)


if __name__ == '__main__':
    unittest.main()
