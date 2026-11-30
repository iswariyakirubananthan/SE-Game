"""Email delivery for account sign-in verification codes and welcome notifications."""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.message import EmailMessage


def send_welcome_email(recipient_email: str, username: str):
    """
    Send a beautiful HTML welcome email to a newly registered player.
    Falls back silently if SMTP is not configured so registration never breaks.
    """
    host     = os.environ.get("MAIL_SERVER",   "smtp.gmail.com")
    port     = int(os.environ.get("MAIL_PORT", "587"))
    mail_user = os.environ.get("MAIL_USERNAME")
    mail_pass = os.environ.get("MAIL_PASSWORD")
    sender   = os.environ.get("MAIL_FROM", mail_user or "")

    if not mail_user or not mail_pass or not sender:
        # Email not configured – skip silently
        return

    subject = "🐵 Welcome to ChimpLogic – The Banana Nexus!"

    html_body = f"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Welcome to ChimpLogic</title>
<style>
  body {{ margin:0; padding:0; background:#0d0a1a; font-family:'Segoe UI',system-ui,sans-serif; }}
  .wrapper {{ max-width:580px; margin:40px auto; background:linear-gradient(145deg,#1a1438,#0f0c24);
              border-radius:20px; overflow:hidden; border:1px solid rgba(124,58,237,0.4);
              box-shadow:0 20px 60px rgba(0,0,0,0.6); }}
  .header {{ background:linear-gradient(135deg,#7c3aed 0%,#0ea5e9 60%,#fbbf24 100%);
             padding:40px 30px; text-align:center; }}
  .chimp {{ font-size:72px; display:block; margin-bottom:10px;
            filter:drop-shadow(0 0 20px rgba(251,191,36,0.8)); }}
  .header h1 {{ margin:0; color:#ffffff; font-size:28px; font-weight:900;
                letter-spacing:-0.5px; text-shadow:0 2px 10px rgba(0,0,0,0.3); }}
  .header p  {{ margin:8px 0 0; color:rgba(255,255,255,0.85); font-size:15px; }}
  .body  {{ padding:36px 32px; }}
  .greeting {{ font-size:22px; font-weight:800; color:#f8fafc; margin-bottom:12px; }}
  .greeting span {{ color:#fbbf24; }}
  .text  {{ font-size:15px; color:#94a3b8; line-height:1.7; margin-bottom:20px; }}
  .features {{ display:flex; gap:12px; flex-wrap:wrap; margin:24px 0; }}
  .feat  {{ flex:1; min-width:140px; background:rgba(124,58,237,0.15);
            border:1px solid rgba(124,58,237,0.3); border-radius:12px;
            padding:16px 14px; text-align:center; }}
  .feat-icon {{ font-size:28px; display:block; margin-bottom:6px; }}
  .feat-title {{ font-size:13px; font-weight:700; color:#e2e8f0; }}
  .cta   {{ display:block; width:fit-content; margin:28px auto 0;
            background:linear-gradient(135deg,#fbbf24,#f59e0b);
            color:#1a102f; font-weight:900; font-size:16px;
            padding:14px 36px; border-radius:50px; text-decoration:none;
            box-shadow:0 6px 24px rgba(251,191,36,0.5);
            letter-spacing:0.3px; }}
  .footer{{ padding:20px 32px; border-top:1px solid rgba(124,58,237,0.2);
            text-align:center; color:#475569; font-size:12px; }}
  .banana-row {{ font-size:20px; letter-spacing:4px; margin-bottom:6px; }}
</style>
</head>
<body>
<div class="wrapper">
  <!-- Header -->
  <div class="header">
    <span class="chimp">🐵</span>
    <h1>Welcome to ChimpLogic!</h1>
    <p>The Banana Nexus · University Math Challenge</p>
  </div>

  <!-- Body -->
  <div class="body">
    <div class="greeting">Hey <span>{username}</span>, you're in! 🎉</div>
    <p class="text">
      Your account has been created successfully. Get ready to flex your brain muscles,
      crack visual math puzzles, and race up the global leaderboard!
    </p>

    <!-- Feature highlights -->
    <div class="features">
      <div class="feat">
        <span class="feat-icon">🧠</span>
        <div class="feat-title">Math Puzzles</div>
      </div>
      <div class="feat">
        <span class="feat-icon">⏱️</span>
        <div class="feat-title">Countdown Timer</div>
      </div>
      <div class="feat">
        <span class="feat-icon">🏆</span>
        <div class="feat-title">Leaderboard</div>
      </div>
      <div class="feat">
        <span class="feat-icon">🍌</span>
        <div class="feat-title">Banana Points</div>
      </div>
    </div>

    <p class="text">
      Choose <strong style="color:#6ee7b7;">Easy</strong>,
      <strong style="color:#fde68a;">Medium</strong>, or
      <strong style="color:#fda4af;">Hard</strong> difficulty and start solving.
      Every correct answer earns you banana points — climb the ranks!
    </p>

    <a class="cta" href="#">🎮 Start Playing Now</a>
  </div>

  <!-- Footer -->
  <div class="footer">
    <div class="banana-row">🍌🐵🍌🐵🍌</div>
    <p>ChimpLogic – The Banana Nexus &nbsp;|&nbsp; University of Bedfordshire</p>
    <p style="margin-top:4px;">You're receiving this because you just registered. No action needed.</p>
  </div>
</div>
</body>
</html>
"""

    plain_body = (
        f"Hey {username}, welcome to ChimpLogic – The Banana Nexus!\n\n"
        "Your account has been created. Log in and start solving math puzzles to climb the leaderboard.\n\n"
        "Good luck!\n– The ChimpLogic Team 🐵"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = sender
    msg["To"]      = recipient_email
    msg.attach(MIMEText(plain_body, "plain"))
    msg.attach(MIMEText(html_body,  "html"))

    try:
        smtp_class = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
        with smtp_class(host, port, timeout=10) as smtp:
            if port != 465:
                smtp.starttls()
            smtp.login(mail_user, mail_pass)
            smtp.sendmail(sender, recipient_email, msg.as_string())
    except Exception:
        # Never let email failure break registration
        pass


def send_email_otp(recipient, code):
    """Send an OTP using an SMTP server configured through environment variables."""
    host = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    port = int(os.environ.get("MAIL_PORT", "587"))
    username = os.environ.get("MAIL_USERNAME")
    password = os.environ.get("MAIL_PASSWORD")
    sender = os.environ.get("MAIL_FROM", username or "")

    if not username or not password or not sender:
        raise RuntimeError(
            "Email delivery is not configured. Set MAIL_USERNAME, MAIL_PASSWORD, "
            "and MAIL_FROM environment variables."
        )

    message = EmailMessage()
    message["Subject"] = "Your ChimpLogic verification code"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"Your ChimpLogic verification code is {code}.\n\n"
        "It expires in 5 minutes. If you did not request this code, you can ignore this email."
    )

    smtp_class = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with smtp_class(host, port, timeout=10) as smtp:
        if port != 465:
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(message)
