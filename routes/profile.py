"""
routes/profile.py - User Profile, Avatar & History Blueprint
============================================================
Demonstrates:
  - Module 9: User Profile
  - Theme D: Virtual Identity
  - Displays user account info, total stats, full score history,
    and profile picture upload/customization.
"""

import os
import uuid
from flask import (
    Blueprint, render_template, session, request,
    redirect, url_for, flash, current_app
)
from werkzeug.utils import secure_filename
from routes.auth import login_required
from models.user import UserModel
from models.score import ScoreModel

profile_bp = Blueprint('profile', __name__)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_avatar_folder():
    """Returns absolute path to the avatars upload directory and ensures it exists."""
    folder = os.path.join(current_app.root_path, 'static', 'uploads', 'avatars')
    os.makedirs(folder, exist_ok=True)
    return folder


@profile_bp.route('/profile')
@login_required
def index():
    """
    Renders the authenticated user's profile view with their registration details,
    aggregated statistics, custom profile picture, and full game history.
    """
    user_id = session['user_id']
    user = UserModel.get_by_id(user_id)
    stats = UserModel.get_user_stats(user_id)
    history = ScoreModel.get_user_history(user_id, limit=25)

    return render_template(
        'profile.html',
        user=user,
        stats=stats,
        history=history
    )


@profile_bp.route('/profile/avatar/upload', methods=['POST'])
@login_required
def upload_avatar():
    """
    Handles user profile picture upload.
    Validates file format, size, and securely stores the image.
    """
    user_id = session['user_id']
    user = UserModel.get_by_id(user_id)

    if 'avatar_file' not in request.files:
        flash('No file selected. Please choose an image to upload.', 'danger')
        return redirect(url_for('profile.index'))

    file = request.files['avatar_file']
    if not file or file.filename.strip() == '':
        flash('No file selected. Please choose an image to upload.', 'danger')
        return redirect(url_for('profile.index'))

    if not allowed_file(file.filename):
        flash('Invalid image format! Allowed formats: PNG, JPG, JPEG, GIF, WEBP.', 'danger')
        return redirect(url_for('profile.index'))

    # Read bytes to check file size
    file_bytes = file.read()
    if len(file_bytes) > MAX_FILE_SIZE:
        flash('Image file is too large! Maximum allowed size is 5MB.', 'danger')
        return redirect(url_for('profile.index'))

    # Extract extension and generate a clean unique filename
    ext = file.filename.rsplit('.', 1)[1].lower()
    unique_filename = f"avatar_{user_id}_{uuid.uuid4().hex[:10]}.{ext}"

    avatar_folder = get_avatar_folder()

    # Remove previous avatar image if it exists on disk
    if user and user['profile_pic']:
        old_path = os.path.join(avatar_folder, user['profile_pic'])
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass

    # Save new avatar file
    file_path = os.path.join(avatar_folder, unique_filename)
    with open(file_path, 'wb') as f:
        f.write(file_bytes)

    # Update database
    UserModel.update_profile_pic(user_id, unique_filename)
    flash('Profile picture updated successfully! 📸', 'success')
    return redirect(url_for('profile.index'))


@profile_bp.route('/profile/avatar/remove', methods=['POST'])
@login_required
def remove_avatar():
    """
    Removes custom profile picture and reverts user's identity back to default avatar.
    """
    user_id = session['user_id']
    user = UserModel.get_by_id(user_id)

    if user and user['profile_pic']:
        avatar_folder = get_avatar_folder()
        old_path = os.path.join(avatar_folder, user['profile_pic'])
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass
        UserModel.remove_profile_pic(user_id)
        flash('Custom profile picture removed. Reverted to default avatar 🐵.', 'info')
    else:
        flash('No custom profile picture to remove.', 'warning')

    return redirect(url_for('profile.index'))
