"""
routes/auth.py - Authentication & Session Identity Blueprint
============================================================
Demonstrates:
  - Theme D: Virtual Identity
    * Secure Registration with OTP Email Verification
    * Login with mandatory OTP verification
    * Flask session-based identity state & cookie management
    * Protected route decorator (@login_required)
    * Session termination (Logout)
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, session, g
from functools import wraps
import hashlib
import hmac
import logging
import re
import secrets
import smtplib
import time
from flask import current_app
from models.user import UserModel
from services.email_service import send_email_otp, send_welcome_email

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger(__name__)
MFA_CODE_TTL_SECONDS = 300
MFA_MAX_ATTEMPTS = 5


def login_required(view):
    """
    Decorator that enforces authentication on protected routes.
    If the user is not authenticated in the session, they are redirected
    to the login page with an informative message.
    """
    @wraps(view)
    def wrapped_view(**kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this area.", "warning")
            return redirect(url_for('auth.login', next=request.path))
        return view(**kwargs)
    return wrapped_view


@auth_bp.before_app_request
def load_logged_in_user():
    """
    Flask hook that runs before every incoming request.
    If a user_id exists in session cookies, loads the user record into Flask's 'g' context.
    This makes user information readily available in all Jinja templates.
    """
    user_id = session.get('user_id')
    if user_id is None:
        g.user = None
    else:
        g.user = UserModel.get_by_id(user_id)


def is_valid_email(email):
    """Validates email format using regex pattern."""
    pattern = r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$'
    return re.match(pattern, email.strip()) is not None


def _safe_next_page(next_page):
    if next_page and next_page.startswith('/') and not next_page.startswith('//') and '\\' not in next_page:
        return next_page
    return url_for('dashboard.index')


def _otp_digest(user_id, code):
    key = str(current_app.secret_key).encode()
    return hmac.new(key, f'{user_id}:{code}'.encode(), hashlib.sha256).hexdigest()


def _make_digest(namespace, code):
    """Generic HMAC digest for any namespace:code pair."""
    key = str(current_app.secret_key).encode()
    return hmac.new(key, f'{namespace}:{code}'.encode(), hashlib.sha256).hexdigest()


def _send_pending_code(user, purpose, next_page=None, provider=None):
    code = f'{secrets.randbelow(1_000_000):06d}'
    if purpose == 'mfa_pending':
        session.clear()
    try:
        send_email_otp(user['email'], code)
    except (OSError, RuntimeError, smtplib.SMTPException, ValueError):
        logger.exception("Could not send email verification code to user %s", user['id'])
        flash("We couldn't send a verification code. Check the email server configuration and try again.", "danger")
        return False

    session[f'{purpose}_user_id'] = user['id']
    session[f'{purpose}_code_hash'] = _otp_digest(user['id'], code)
    session[f'{purpose}_expires_at'] = int(time.time()) + MFA_CODE_TTL_SECONDS
    session[f'{purpose}_attempts'] = 0
    session[f'{purpose}_sent_at'] = int(time.time())
    if next_page:
        session[f'{purpose}_next'] = next_page
    if provider:
        session[f'{purpose}_provider'] = provider
    session.permanent = True
    return True


def _verify_pending_code(purpose, user_id, code):
    if not re.fullmatch(r'\d{6}', code):
        return False
    if time.time() > session.get(f'{purpose}_expires_at', 0):
        return False
    expected_hash = session.get(f'{purpose}_code_hash', '')
    return hmac.compare_digest(expected_hash, _otp_digest(user_id, code))


def _complete_login(user, provider=None):
    new_player = session.get('new_player', False)   # preserve flag across session.clear()
    session.clear()
    session['user_id'] = user['id']
    session['username'] = user['username']
    if provider:
        session['auth_provider'] = provider
    if new_player:
        session['show_welcome'] = True   # dashboard will read & pop this once
    session.permanent = True


def _start_login(user, provider=None, next_page=None):
    if UserModel.email_mfa_enabled(user['id']):
        if not _send_pending_code(user, 'mfa_pending', next_page, provider):
            return redirect(url_for('auth.login'))
        flash("A verification code has been sent to your email address.", "info")
        return redirect(url_for('auth.verify_mfa'))

    _complete_login(user, provider)
    if provider == 'google':
        flash(f"Successfully signed in with Google as {user['username']}!", "success")
    else:
        flash(f"Welcome back, {user['username']}! Ready to solve some banana puzzles?", "success")
    return redirect(_safe_next_page(next_page))


# ================================================================
# REGISTRATION WITH OTP VERIFICATION
# ================================================================

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """
    Module 2: User Registration with OTP Email Verification.
    Step 1: Validate form → send OTP.
    Step 2: Verify OTP at /verify-email → create account.
    """
    if session.get('user_id'):
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        username         = request.form.get('username', '').strip()
        email            = request.form.get('email', '').strip()
        password         = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        # Validation
        if not username or not email or not password or not confirm_password:
            flash("All fields are required.", "danger")
            return render_template('register.html', username=username, email=email)
        if len(username) < 3 or len(username) > 25:
            flash("Username must be between 3 and 25 characters.", "danger")
            return render_template('register.html', username=username, email=email)
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            flash("Username can only contain letters, numbers, and underscores.", "danger")
            return render_template('register.html', username=username, email=email)
        if not is_valid_email(email):
            flash("Please enter a valid email address.", "danger")
            return render_template('register.html', username=username, email=email)
        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template('register.html', username=username, email=email)
        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template('register.html', username=username, email=email)

        # Check duplicates before sending OTP
        if UserModel.get_by_email(email):
            flash("An account with this email already exists.", "danger")
            return render_template('register.html', username=username, email=email)

        # Generate & send OTP
        code = f'{secrets.randbelow(1_000_000):06d}'
        try:
            send_email_otp(email, code)
        except (OSError, RuntimeError, smtplib.SMTPException, ValueError):
            logger.exception("Could not send signup OTP to %s", email)
            flash("Could not send verification email. Please check your address or try again.", "danger")
            return render_template('register.html', username=username, email=email)

        # Stash pending registration in session
        session['reg_pending_email']      = email
        session['reg_pending_username']   = username
        session['reg_pending_password']   = password
        session['reg_pending_code_hash']  = _make_digest(email, code)
        session['reg_pending_expires_at'] = int(time.time()) + MFA_CODE_TTL_SECONDS
        session['reg_pending_attempts']   = 0
        session['reg_pending_sent_at']    = int(time.time())
        session.permanent = True

        flash(f"A 6-digit verification code has been sent to {email}. Please check your inbox.", "info")
        return redirect(url_for('auth.verify_register_otp'))

    return render_template('register.html')


@auth_bp.route('/verify-email', methods=['GET', 'POST'])
def verify_register_otp():
    """Step 2 of registration: verify OTP → create account."""
    email = session.get('reg_pending_email')
    if not email:
        flash("Please fill in the registration form first.", "warning")
        return redirect(url_for('auth.register'))

    if request.method == 'POST':
        code         = request.form.get('code', '').strip().replace(' ', '')
        attempts_key = 'reg_pending_attempts'

        if session.get(attempts_key, 0) >= MFA_MAX_ATTEMPTS:
            session.clear()
            flash("Too many incorrect attempts. Please register again.", "danger")
            return redirect(url_for('auth.register'))

        if time.time() > session.get('reg_pending_expires_at', 0):
            session.clear()
            flash("Your verification code has expired. Please register again.", "danger")
            return redirect(url_for('auth.register'))

        if re.fullmatch(r'\d{6}', code):
            expected = _make_digest(email, code)
            if hmac.compare_digest(expected, session.get('reg_pending_code_hash', '')):
                username = session.pop('reg_pending_username')
                password = session.pop('reg_pending_password')
                for k in ['reg_pending_email', 'reg_pending_code_hash',
                          'reg_pending_expires_at', 'reg_pending_attempts', 'reg_pending_sent_at']:
                    session.pop(k, None)

                user_id, error = UserModel.create_user(username, email, password)
                if error:
                    flash(error, "danger")
                    return redirect(url_for('auth.register'))

                try:
                    send_welcome_email(email, username)
                except Exception:
                    pass

                session['new_player'] = True
                flash("✅ Email verified! Your account is ready. Please log in.", "success")
                return redirect(url_for('auth.login'))

        session[attempts_key] = session.get(attempts_key, 0) + 1
        remaining = MFA_MAX_ATTEMPTS - session[attempts_key]
        flash(f"Invalid code. {remaining} attempt(s) remaining.", "danger")

    masked = email[:2] + '***@' + email.split('@')[-1] if '@' in email else email
    return render_template('verify_otp.html',
                           purpose='signup',
                           masked_email=masked,
                           resend_url=url_for('auth.resend_register_otp'))


@auth_bp.route('/verify-email/resend', methods=['POST'])
def resend_register_otp():
    email = session.get('reg_pending_email')
    if not email:
        return redirect(url_for('auth.register'))
    if time.time() - session.get('reg_pending_sent_at', 0) < 30:
        flash("Please wait 30 seconds before requesting another code.", "warning")
        return redirect(url_for('auth.verify_register_otp'))
    code = f'{secrets.randbelow(1_000_000):06d}'
    try:
        send_email_otp(email, code)
        session['reg_pending_code_hash']  = _make_digest(email, code)
        session['reg_pending_expires_at'] = int(time.time()) + MFA_CODE_TTL_SECONDS
        session['reg_pending_attempts']   = 0
        session['reg_pending_sent_at']    = int(time.time())
        flash("A new verification code has been sent.", "info")
    except Exception:
        flash("Could not resend code. Please try again.", "danger")
    return redirect(url_for('auth.verify_register_otp'))


# ================================================================
# LOGIN WITH OTP VERIFICATION
# ================================================================

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """
    Module 3: User Login with OTP Email Verification.
    Step 1: Check password → send OTP.
    Step 2: Verify OTP at /verify-login → start session.
    """
    if session.get('user_id'):
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not email or not password:
            flash("Please provide both email and password.", "danger")
            return render_template('login.html', email=email)

        user = UserModel.get_by_email(email)

        # Constant-time comparison via Werkzeug check_password_hash prevents timing attacks
        if user is None or not UserModel.verify_password(user['password_hash'], password):
            flash("Invalid email or password. Please try again.", "danger")
            return render_template('login.html', email=email)

        # Always send login OTP
        code = f'{secrets.randbelow(1_000_000):06d}'
        try:
            send_email_otp(user['email'], code)
        except (OSError, RuntimeError, smtplib.SMTPException, ValueError):
            logger.exception("Could not send login OTP to %s", user['email'])
            flash("Could not send verification code. Check email server configuration.", "danger")
            return render_template('login.html', email=email)

        next_page = request.args.get('next')
        session['login_pending_user_id']   = user['id']
        session['login_pending_code_hash'] = _make_digest(str(user['id']), code)
        session['login_pending_expires_at']= int(time.time()) + MFA_CODE_TTL_SECONDS
        session['login_pending_attempts']  = 0
        session['login_pending_sent_at']   = int(time.time())
        if next_page:
            session['login_pending_next']  = next_page
        session.permanent = True

        flash(f"A verification code has been sent to your email. Please check your inbox.", "info")
        return redirect(url_for('auth.verify_login_otp'))

    return render_template('login.html')


@auth_bp.route('/verify-login', methods=['GET', 'POST'])
def verify_login_otp():
    """Step 2 of login: verify OTP → start authenticated session."""
    user_id = session.get('login_pending_user_id')
    if not user_id:
        flash("Please log in first.", "warning")
        return redirect(url_for('auth.login'))

    user = UserModel.get_by_id(user_id)
    if not user:
        session.clear()
        flash("Account not found. Please log in again.", "danger")
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        code         = request.form.get('code', '').strip().replace(' ', '')
        attempts_key = 'login_pending_attempts'

        if session.get(attempts_key, 0) >= MFA_MAX_ATTEMPTS:
            session.clear()
            flash("Too many incorrect attempts. Please log in again.", "danger")
            return redirect(url_for('auth.login'))

        if time.time() > session.get('login_pending_expires_at', 0):
            session.clear()
            flash("Verification code expired. Please log in again.", "danger")
            return redirect(url_for('auth.login'))

        if re.fullmatch(r'\d{6}', code):
            expected = _make_digest(str(user_id), code)
            if hmac.compare_digest(expected, session.get('login_pending_code_hash', '')):
                next_page = session.pop('login_pending_next', None)
                for k in ['login_pending_user_id', 'login_pending_code_hash',
                          'login_pending_expires_at', 'login_pending_attempts', 'login_pending_sent_at']:
                    session.pop(k, None)
                _complete_login(user)
                flash(f"✅ Verified! Welcome back, {user['username']}! Ready to play?", "success")
                return redirect(_safe_next_page(next_page))

        session[attempts_key] = session.get(attempts_key, 0) + 1
        remaining = MFA_MAX_ATTEMPTS - session[attempts_key]
        flash(f"Invalid code. {remaining} attempt(s) remaining.", "danger")

    email = user['email'] if user else ''
    masked = email[:2] + '***@' + email.split('@')[-1] if '@' in email else email
    return render_template('verify_otp.html',
                           purpose='login',
                           masked_email=masked,
                           resend_url=url_for('auth.resend_login_otp'))


@auth_bp.route('/verify-login/resend', methods=['POST'])
def resend_login_otp():
    user_id = session.get('login_pending_user_id')
    if not user_id:
        return redirect(url_for('auth.login'))
    if time.time() - session.get('login_pending_sent_at', 0) < 30:
        flash("Please wait 30 seconds before requesting another code.", "warning")
        return redirect(url_for('auth.verify_login_otp'))
    user = UserModel.get_by_id(user_id)
    if not user:
        session.clear()
        return redirect(url_for('auth.login'))
    code = f'{secrets.randbelow(1_000_000):06d}'
    try:
        send_email_otp(user['email'], code)
        session['login_pending_code_hash']  = _make_digest(str(user_id), code)
        session['login_pending_expires_at'] = int(time.time()) + MFA_CODE_TTL_SECONDS
        session['login_pending_attempts']   = 0
        session['login_pending_sent_at']    = int(time.time())
        flash("A new verification code has been sent.", "info")
    except Exception:
        flash("Could not resend code. Please try again.", "danger")
    return redirect(url_for('auth.verify_login_otp'))


# ================================================================
# MFA (keep existing flows for profile-based MFA toggle)
# ================================================================

@auth_bp.route('/mfa/verify', methods=['GET', 'POST'])
def verify_mfa():
    pending_user_id = session.get('mfa_pending_user_id')
    if pending_user_id is None:
        flash("Please sign in before verifying an authenticator code.", "warning")
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        code = request.form.get('code', '').strip().replace(' ', '')
        attempts_key = 'mfa_pending_attempts'
        if session.get(attempts_key, 0) >= MFA_MAX_ATTEMPTS:
            session.clear()
            flash("Too many incorrect codes. Please sign in again.", "danger")
            return redirect(url_for('auth.login'))
        if _verify_pending_code('mfa_pending', pending_user_id, code):
            user = UserModel.get_by_id(pending_user_id)
            if user:
                next_page = session.get('mfa_pending_next')
                provider = session.get('mfa_pending_provider')
                _complete_login(user, provider)
                flash("Email code verified. You are now signed in.", "success")
                return redirect(_safe_next_page(next_page))

        session[attempts_key] = session.get(attempts_key, 0) + 1
        flash("Invalid or expired email code. Please try again.", "danger")

    return render_template('mfa_verify.html')


@auth_bp.route('/mfa/setup', methods=['GET', 'POST'])
@login_required
def setup_mfa():
    user_id = session['user_id']
    user = UserModel.get_by_id(user_id)
    if UserModel.email_mfa_enabled(user_id):
        flash("Email verification is already enabled.", "info")
        return redirect(url_for('profile.index'))

    if not user:
        flash("Could not find your account. Please sign in again.", "danger")
        return redirect(url_for('auth.logout'))

    if request.method == 'POST':
        code = request.form.get('code', '').strip().replace(' ', '')
        if session.get('mfa_setup_user_id') != user_id:
            flash("Request a new verification code before continuing.", "danger")
        elif session.get('mfa_setup_attempts', 0) >= MFA_MAX_ATTEMPTS:
            session.pop('mfa_setup_code_hash', None)
            flash("Too many incorrect codes. Request a new verification code.", "danger")
        elif _verify_pending_code('mfa_setup', user_id, code):
            UserModel.set_email_mfa(user_id, True)
            for key in list(session):
                if key.startswith('mfa_setup_'):
                    session.pop(key, None)
            flash("Email verification is enabled for your account.", "success")
            return redirect(url_for('profile.index'))
        else:
            session['mfa_setup_attempts'] = session.get('mfa_setup_attempts', 0) + 1
            flash("Invalid or expired code. Please try again.", "danger")

    if (not session.get('mfa_setup_code_hash')
            or time.time() > session.get('mfa_setup_expires_at', 0)):
        if not _send_pending_code(user, 'mfa_setup'):
            return redirect(url_for('profile.index'))
        flash("A setup verification code was sent to your email address.", "info")

    return render_template('mfa_setup.html', email=user['email'])


@auth_bp.route('/mfa/verify/resend', methods=['POST'])
def resend_mfa_code():
    user_id = session.get('mfa_pending_user_id')
    if user_id is None:
        return redirect(url_for('auth.login'))
    user = UserModel.get_by_id(user_id)
    if not user:
        session.clear()
        flash("Could not find your account. Please sign in again.", "danger")
        return redirect(url_for('auth.login'))
    if time.time() - session.get('mfa_pending_sent_at', 0) < 30:
        flash("Please wait 30 seconds before requesting another code.", "warning")
        return redirect(url_for('auth.verify_mfa'))
    next_page = session.get('mfa_pending_next')
    provider = session.get('mfa_pending_provider')
    if _send_pending_code(user, 'mfa_pending', next_page, provider):
        flash("A new verification code was sent to your email.", "info")
    return redirect(url_for('auth.verify_mfa'))


@auth_bp.route('/mfa/setup/resend', methods=['POST'])
@login_required
def resend_mfa_setup_code():
    user = UserModel.get_by_id(session['user_id'])
    if not user:
        flash("Could not find your account. Please sign in again.", "danger")
        return redirect(url_for('auth.logout'))
    if UserModel.email_mfa_enabled(user['id']):
        return redirect(url_for('profile.index'))
    if time.time() - session.get('mfa_setup_sent_at', 0) < 30:
        flash("Please wait 30 seconds before requesting another code.", "warning")
        return redirect(url_for('auth.setup_mfa'))
    if _send_pending_code(user, 'mfa_setup'):
        flash("A new setup verification code was sent.", "info")
    return redirect(url_for('auth.setup_mfa'))


@auth_bp.route('/mfa/disable', methods=['POST'])
@login_required
def disable_mfa():
    user_id = session['user_id']
    user = UserModel.get_by_id(user_id)
    if not UserModel.email_mfa_enabled(user_id):
        flash("Email verification is not enabled.", "info")
    elif user and _send_pending_code(user, 'mfa_disable'):
        flash("A verification code was sent to your email address.", "info")
        return redirect(url_for('auth.disable_mfa_confirm'))
    return redirect(url_for('profile.index'))


@auth_bp.route('/mfa/disable/confirm', methods=['GET', 'POST'])
@login_required
def disable_mfa_confirm():
    user_id = session['user_id']
    if (session.get('mfa_disable_user_id') != user_id
            or not UserModel.email_mfa_enabled(user_id)):
        flash("Request an email code before disabling email verification.", "warning")
        return redirect(url_for('profile.index'))

    if request.method == 'POST':
        code = request.form.get('code', '').strip().replace(' ', '')
        attempts_key = 'mfa_disable_attempts'
        if session.get('mfa_disable_user_id') != user_id:
            flash("Request a new verification code before continuing.", "danger")
        elif session.get(attempts_key, 0) >= MFA_MAX_ATTEMPTS:
            flash("Too many incorrect codes. Request a new verification code.", "danger")
        elif _verify_pending_code('mfa_disable', user_id, code):
            UserModel.set_email_mfa(user_id, False)
            for key in list(session):
                if key.startswith('mfa_disable_'):
                    session.pop(key, None)
            flash("Email verification has been disabled.", "success")
            return redirect(url_for('profile.index'))
        else:
            session[attempts_key] = session.get(attempts_key, 0) + 1
            flash("Invalid or expired code. Email verification remains enabled.", "danger")
    return render_template('mfa_disable.html')


@auth_bp.route('/mfa/disable/resend', methods=['POST'])
@login_required
def resend_mfa_disable_code():
    user = UserModel.get_by_id(session['user_id'])
    if not user or not UserModel.email_mfa_enabled(user['id']):
        return redirect(url_for('profile.index'))
    if time.time() - session.get('mfa_disable_sent_at', 0) < 30:
        flash("Please wait 30 seconds before requesting another code.", "warning")
        return redirect(url_for('auth.disable_mfa_confirm'))
    if _send_pending_code(user, 'mfa_disable'):
        flash("A new verification code was sent.", "info")
    return redirect(url_for('auth.disable_mfa_confirm'))


@auth_bp.route('/google-login', methods=['GET', 'POST'])
def google_login():
    """
    Google Sign-In Integration (Theme D: Virtual Identity & OAuth Simulation)
    """
    if request.method == 'POST':
        google_email = request.form.get('google_email', '').strip().lower()
        google_name  = request.form.get('google_name', '').strip()
    else:
        google_email = request.args.get('email', '').strip().lower()
        google_name  = request.args.get('name', '').strip()

    if not google_email:
        google_email = "student.uob@gmail.com"
        google_name  = "Bedfordshire Gamer"

    if not is_valid_email(google_email):
        flash("Invalid Google email address provided.", "danger")
        return redirect(url_for('auth.login'))

    user, error = UserModel.get_or_create_google_user(google_email, google_name)
    if error:
        flash(error, "danger")
        return redirect(url_for('auth.login'))

    return _start_login(user, provider='google')


@auth_bp.route('/logout')
def logout():
    """
    Module 10: Logout
    Clears the authenticated Flask session and redirects to the home page.
    """
    session.clear()
    flash("You have been successfully logged out. See you next time!", "info")
    return redirect(url_for('home.index'))
