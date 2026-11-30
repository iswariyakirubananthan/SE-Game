/**
 * static/js/game.js - Interactive Game Engine
 * ============================================
 * Demonstrates:
 *   - Theme C: Event-Driven Programming
 *     * DOMContentLoaded: Initializes game session
 *     * Click Events: Submit button, Quit button, Modal action buttons
 *     * Keyboard Events: Enter key on answer input
 *     * Timer Events: setInterval for 1-second countdown ticks & clearInterval
 *     * Asynchronous Network Events: fetch() API communicating with Flask backend
 *   - Security: Puzzle solution is NEVER known to client JS; only evaluated on Python server.
 *
 *   Cartoon Animations & Sound Effects:
 *     - Animated intro screen with countdown (3‑2‑1)
 *     - Score-pop bubbles and flying emojis on correct answers
 *     - Cartoon wrong-answer flash with shake
 *     - Animated Game-Over modal with score counter
 *     - Web Audio API sound: intro fanfare, correct chime, wrong buzz, game-over jingle
 */

class BananaGameEngine {
  constructor(difficulty) {
    this.difficulty = difficulty;
    this.timeLimit = 60;
    this.timeRemaining = 60;
    this.timerInterval = null;
    this.isSubmitting = false;
    this.audioContext = null;
    this.soundEnabled = localStorage.getItem('chimplogic-sound') !== 'off'; // default ON
    this.hasPlayedEntrySound = false;

    // Cache DOM Elements
    this.hudTimer    = document.getElementById('hud-timer');
    this.hudLives    = document.getElementById('hud-lives');
    this.hudScore    = document.getElementById('hud-score');
    this.hudQuestion = document.getElementById('hud-question');
    this.puzzleImage   = document.getElementById('puzzle-image');
    this.puzzleLoading = document.getElementById('puzzle-loading');
    this.answerInput = document.getElementById('answer-input');
    this.submitBtn   = document.getElementById('submit-btn');
    this.quitBtn     = document.getElementById('quit-btn');
    this.feedbackBanner = document.getElementById('feedback-banner');
    this.soundToggle    = document.getElementById('sound-toggle');
    this.scorePopLayer  = document.getElementById('score-pop-layer');
    this.gameArena      = document.getElementById('game-arena-wrap');

    // Modal Elements
    this.gameOverModal  = document.getElementById('game-over-modal');
    this.modalFinalScore = document.getElementById('modal-final-score');
    this.modalReason    = document.getElementById('modal-reason');
    this.modalIcon      = document.getElementById('modal-icon-emoji');
    this.modalTitle     = document.getElementById('modal-title-text');

    this.updateSoundToggle();
    this.initEventListeners();

    // Run cartoon intro THEN start game
    this.runCartoonIntro(() => {
      this.startGame();
    });
  }

  /* ============================================================
     CARTOON INTRO – countdown 3-2-1 then reveal arena
     ============================================================ */
  runCartoonIntro(callback) {
    const overlay   = document.getElementById('cartoon-intro');
    const countEl   = document.getElementById('cartoon-countdown');
    if (!overlay) { callback(); return; }

    const labels = ['3', '2', '1', 'GO! 🍌'];
    let idx = 0;

    const tick = () => {
      if (idx < labels.length) {
        countEl.textContent = labels[idx];
        countEl.style.animation = 'none';
        void countEl.offsetWidth;
        countEl.style.animation = '';
        // play beep
        if (idx < 3) this._playBeep(idx === 0 ? 440 : idx === 1 ? 523 : 659, 0.18, 0.18);
        else          this._playBeep(880, 0.22, 0.4); // GO!
        idx++;
        setTimeout(tick, idx < labels.length ? 900 : 600);
      } else {
        // Fade out intro, reveal arena
        overlay.style.animation = 'introFadeOut 0.45s ease-in forwards';
        setTimeout(() => {
          overlay.style.display = 'none';
          this.gameArena.style.opacity = '1';
          this.gameArena.classList.add('arena-visible');
          this._playIntroCelebration();
          callback();
        }, 450);
      }
    };

    // Small delay so fonts load
    setTimeout(tick, 400);
  }

  /* ============================================================
     EVENT LISTENERS  (Theme C)
     ============================================================ */
  initEventListeners() {
    // 1. Submit Button Click
    this.submitBtn.addEventListener('click', () => this.handleAnswerSubmit());

    // 2. Enter Key on input
    this.answerInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); this.handleAnswerSubmit(); }
    });

    // 3. Quit Button
    this.quitBtn.addEventListener('click', () => {
      if (confirm('Are you sure you want to end this game? Your current score will be saved.')) {
        this.quitGame();
      }
    });

    // 4. Sound Toggle
    this.soundToggle.addEventListener('click', () => this.toggleSound());

    // 5. Auto-focus input
    window.addEventListener('load', () => this.answerInput.focus());
  }

  /* ============================================================
     GAME START  (Theme B & C)
     ============================================================ */
  async startGame() {
    this.setLoading(true);
    try {
      const response = await fetch('/game/api/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ difficulty: this.difficulty })
      });
      const data = await response.json();
      if (data.status === 'success') {
        this.timeLimit = data.time_limit;
        this.updateHUD(data.score, data.lives, data.question_number);
        this.loadPuzzleImage(data.question_image);
        this.startTimer();
      } else {
        alert('Failed to initialize game: ' + (data.message || 'Unknown error'));
      }
    } catch (err) {
      console.error('Error starting game:', err);
      alert('Network error. Please try again.');
    } finally {
      this.setLoading(false);
    }
  }

  /* ============================================================
     TIMER  (Theme C: setInterval)
     ============================================================ */
  startTimer() {
    this.stopTimer();
    this.timeRemaining = this.timeLimit;
    this.renderTimerDisplay();
    this.timerInterval = setInterval(() => {
      this.timeRemaining -= 1;
      this.renderTimerDisplay();
      if (this.timeRemaining <= 5 && this.timeRemaining > 0) {
        this._playBeep(330, 0.08, 0.1); // tick sound when urgent
      }
      if (this.timeRemaining <= 0) {
        this.stopTimer();
        this.handleTimeout();
      }
    }, 1000);
  }

  stopTimer() {
    if (this.timerInterval) { clearInterval(this.timerInterval); this.timerInterval = null; }
  }

  renderTimerDisplay() {
    this.hudTimer.textContent = `${this.timeRemaining}s`;
    if (this.timeRemaining <= 10) this.hudTimer.classList.add('urgent');
    else                          this.hudTimer.classList.remove('urgent');
  }

  /* ============================================================
     TIMEOUT HANDLER
     ============================================================ */
  async handleTimeout() {
    this.showFeedback('wrong', '⏰ Time is up! 1 life lost.');
    this._playWrongSound();
    this.setLoading(true);
    try {
      const res  = await fetch('/game/api/timeout', { method: 'POST', headers: { 'Content-Type': 'application/json' } });
      const data = await res.json();
      if (data.status === 'game_over') {
        this.triggerGameOver(data.final_score, data.message);
      } else if (data.status === 'timeout') {
        this.spawnWrongPop('⏰ TIME!');
        this.shakePuzzleCard();
        this.updateHUD(data.score, data.lives, data.question_number);
        this.loadPuzzleImage(data.next_question_image);
        this.startTimer();
      }
    } catch (err) {
      console.error('Timeout handler error:', err);
    } finally {
      this.setLoading(false);
    }
  }

  /* ============================================================
     ANSWER SUBMISSION  (Theme C: click/key event)
     ============================================================ */
  async handleAnswerSubmit() {
    if (this.isSubmitting) return;

    const answer = this.answerInput.value.trim();
    if (!answer || isNaN(answer)) {
      this.showFeedback('wrong', 'Please enter a valid number!');
      this.answerInput.focus();
      return;
    }

    this.isSubmitting = true;
    this.stopTimer();

    try {
      const res  = await fetch('/game/api/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer: parseInt(answer, 10) })
      });
      const data = await res.json();

      if (data.status === 'correct') {
        // ★ CARTOON CORRECT ★
        this.triggerConfetti();
        this._playCorrectSound();
        this.animateCorrectAnswer();
        this.spawnScorePop('+' + data.score, data.points_per_correct);
        this.showFeedback('correct', data.message);
        this.updateHUD(data.score, data.lives, data.question_number);
        this.answerInput.value = '';
        this.loadPuzzleImage(data.next_question_image);
        this.startTimer();

      } else if (data.status === 'wrong') {
        // ★ CARTOON WRONG ★
        this._playWrongSound();
        this.shakePuzzleCard();
        this.spawnWrongPop('❌ WRONG!');
        this.showFeedback('wrong', data.message);
        this.updateHUD(data.score, data.lives, data.question_number);
        this.answerInput.value = '';
        this.loadPuzzleImage(data.next_question_image);
        this.startTimer();

      } else if (data.status === 'game_over') {
        this._playWrongSound();
        this.shakePuzzleCard();
        this.triggerGameOver(data.final_score, data.message);

      } else {
        this.showFeedback('wrong', data.message || 'Error submitting answer');
        this.startTimer();
      }
    } catch (err) {
      console.error('Answer submission error:', err);
      this.showFeedback('wrong', 'Connection error. Retrying timer.');
      this.startTimer();
    } finally {
      this.isSubmitting = false;
      this.answerInput.focus();
    }
  }

  /* ============================================================
     HUD UPDATE
     ============================================================ */
  updateHUD(score, lives, questionNumber) {
    if (this.hudScore) {
      this.hudScore.textContent = score;
      // Cartoon score pop animation on HUD
      this.hudScore.classList.remove('hud-score-pop');
      void this.hudScore.offsetWidth;
      this.hudScore.classList.add('hud-score-pop');
    }
    if (this.hudLives) {
      let hearts = '';
      for (let i = 0; i < lives; i++) hearts += '❤️ ';
      this.hudLives.textContent = hearts || '💔';
    }
    if (this.hudQuestion && questionNumber) {
      this.hudQuestion.textContent = `#${questionNumber}`;
    }
  }

  /* ============================================================
     PUZZLE IMAGE LOADER
     ============================================================ */
  loadPuzzleImage(imageUrl) {
    this.setLoading(true);
    this.puzzleImage.src = imageUrl;
    this.puzzleImage.onload  = () => { this.setLoading(false); this.answerInput.focus(); };
    this.puzzleImage.onerror = () => { this.setLoading(false); this.showFeedback('wrong', 'Puzzle image could not be loaded.'); };
  }

  setLoading(isLoading) {
    if (isLoading) {
      this.puzzleLoading.style.display = 'flex';
      this.puzzleImage.style.display   = 'none';
      this.submitBtn.disabled = true;
    } else {
      this.puzzleLoading.style.display = 'none';
      this.puzzleImage.style.display   = 'block';
      this.submitBtn.disabled = false;
    }
  }

  /* ============================================================
     ★ CARTOON SCORE POP BUBBLES ★
     ============================================================ */
  spawnScorePop(label, pts) {
    if (!this.scorePopLayer) return;
    const rect  = this.hudScore ? this.hudScore.getBoundingClientRect() : { left: window.innerWidth/2, top: window.innerHeight/2 };
    const cx    = rect.left + rect.width / 2;
    const cy    = rect.top  + rect.height / 2;

    // Score bubble
    const el = document.createElement('div');
    el.className = 'score-pop-bubble';
    el.textContent = label;
    el.style.left = (cx - 40) + 'px';
    el.style.top  = cy + 'px';
    this.scorePopLayer.appendChild(el);
    setTimeout(() => el.remove(), 1300);

    // Flying emojis
    const emojis = ['⭐', '🌟', '🎉', '🍌', '✨', '🎊'];
    for (let i = 0; i < 5; i++) {
      const e = document.createElement('div');
      e.className = 'score-pop-emoji';
      e.textContent = emojis[Math.floor(Math.random() * emojis.length)];
      const angle = (i / 5) * 2 * Math.PI;
      e.style.left = (cx + Math.cos(angle) * 60) + 'px';
      e.style.top  = (cy + Math.sin(angle) * 40) + 'px';
      e.style.animationDelay = (i * 0.07) + 's';
      this.scorePopLayer.appendChild(e);
      setTimeout(() => e.remove(), 1300);
    }
  }

  spawnWrongPop(label) {
    if (!this.scorePopLayer) return;
    const cx = window.innerWidth / 2;
    const cy = window.innerHeight * 0.42;
    const el = document.createElement('div');
    el.className = 'wrong-pop-bubble';
    el.textContent = label;
    el.style.left = (cx - 70) + 'px';
    el.style.top  = cy + 'px';
    this.scorePopLayer.appendChild(el);
    setTimeout(() => el.remove(), 1200);
  }

  /* ============================================================
     FEEDBACK BANNER
     ============================================================ */
  showFeedback(type, text) {
    this.feedbackBanner.className = `feedback-banner ${type}`;
    this.feedbackBanner.textContent = text;
    this.feedbackBanner.style.display = 'block';
    setTimeout(() => {
      if (this.feedbackBanner) this.feedbackBanner.style.display = 'none';
    }, 2800);
  }

  /* ============================================================
     CARD ANIMATIONS
     ============================================================ */
  animateCorrectAnswer() {
    const card = document.querySelector('.puzzle-card');
    if (!card) return;
    card.classList.remove('correct-answer');
    void card.offsetWidth;
    card.classList.add('correct-answer');
    setTimeout(() => card.classList.remove('correct-answer'), 700);
  }

  shakePuzzleCard() {
    const card = document.querySelector('.puzzle-card');
    if (!card) return;
    card.classList.remove('card-shake');
    void card.offsetWidth;
    card.classList.add('card-shake');
    setTimeout(() => card.classList.remove('card-shake'), 600);
  }

  /* ============================================================
     CONFETTI BURST (canvas)
     ============================================================ */
  triggerConfetti() {
    const canvas = document.getElementById('confetti-canvas');
    if (!canvas) return;
    canvas.style.display = 'block';
    const ctx = canvas.getContext('2d');
    canvas.width  = window.innerWidth;
    canvas.height = window.innerHeight;

    const colors = ['#fbbf24','#f43f5e','#38bdf8','#10b981','#a855f7','#f59e0b','#ec4899','#ffffff'];
    const particles = [];
    for (let i = 0; i < 90; i++) {
      particles.push({
        x:  canvas.width / 2 + (Math.random() - 0.5) * 200,
        y:  canvas.height * 0.42,
        vx: (Math.random() - 0.5) * 20,
        vy: (Math.random() - 0.75) * 22,
        size:  Math.random() * 10 + 4,
        color: colors[Math.floor(Math.random() * colors.length)],
        rotation: Math.random() * 360,
        spin:  (Math.random() - 0.5) * 14,
        alpha: 1,
        shape: Math.random() > 0.5 ? 'rect' : 'star'
      });
    }

    let af;
    const render = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      let alive = false;
      particles.forEach(p => {
        p.x  += p.vx;
        p.y  += p.vy;
        p.vy += 0.52;
        p.rotation += p.spin;
        p.alpha    -= 0.014;
        if (p.alpha > 0) {
          alive = true;
          ctx.save();
          ctx.globalAlpha = p.alpha;
          ctx.translate(p.x, p.y);
          ctx.rotate((p.rotation * Math.PI) / 180);
          ctx.fillStyle = p.color;
          if (p.shape === 'star') {
            this._drawStar(ctx, 0, 0, p.size / 2, p.size, 5);
          } else {
            ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.5);
          }
          ctx.restore();
        }
      });
      if (alive) af = requestAnimationFrame(render);
      else { ctx.clearRect(0, 0, canvas.width, canvas.height); canvas.style.display = 'none'; cancelAnimationFrame(af); }
    };
    render();
  }

  _drawStar(ctx, cx, cy, ir, or_, points) {
    ctx.beginPath();
    for (let i = 0; i < points * 2; i++) {
      const r     = i % 2 === 0 ? or_ : ir;
      const angle = (i * Math.PI) / points - Math.PI / 2;
      ctx[i === 0 ? 'moveTo' : 'lineTo'](cx + r * Math.cos(angle), cy + r * Math.sin(angle));
    }
    ctx.closePath();
    ctx.fill();
  }

  /* ============================================================
     ★ GAME OVER MODAL – animated score counter ★
     ============================================================ */
  triggerGameOver(finalScore, reason) {
    this.stopTimer();
    this._playGameOverSound();

    // Set icon, title, reason
    if (this.modalIcon)  { this.modalIcon.textContent  = '🐵💔'; this.modalIcon.classList.add('game-over-pulse'); }
    if (this.modalTitle) this.modalTitle.textContent = finalScore > 0 ? '🏁 Game Over!' : '🙈 Better luck next time!';
    if (this.modalReason) this.modalReason.textContent = reason;

    // Animate score from 0 → finalScore
    if (this.modalFinalScore) {
      this.modalFinalScore.textContent = '0';
      this.gameOverModal.classList.add('active');
      let current = 0;
      const step  = Math.max(1, Math.ceil(finalScore / 40));
      const countUp = setInterval(() => {
        current = Math.min(current + step, finalScore);
        this.modalFinalScore.textContent = current;
        if (current >= finalScore) {
          clearInterval(countUp);
          // Final star burst
          if (finalScore > 0) {
            this.modalFinalScore.style.animation = 'modalScoreCount 0.4s ease-out both';
            this.triggerConfetti();
          }
        }
      }, 35);
    }
  }

  /* ============================================================
     SOUND ENGINE  (Web Audio API)
     ============================================================ */
  updateSoundToggle() {
    if (!this.soundToggle) return;
    this.soundToggle.textContent = this.soundEnabled ? '🔊 Sound On' : '🔇 Sound Off';
    this.soundToggle.setAttribute('aria-pressed', String(this.soundEnabled));
    this.soundToggle.title = this.soundEnabled ? 'Mute game sound effects' : 'Enable game sound effects';
  }

  async toggleSound() {
    this.soundEnabled = !this.soundEnabled;
    localStorage.setItem('chimplogic-sound', this.soundEnabled ? 'on' : 'off');
    this.updateSoundToggle();
    if (this.soundEnabled) await this._ensureAudio();
  }

  async _ensureAudio() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    if (!this.audioContext) this.audioContext = new AC();
    if (this.audioContext.state === 'suspended') {
      try { await this.audioContext.resume(); } catch(e) { console.warn(e); }
    }
  }

  _playBeep(freq, vol, dur) {
    if (!this.soundEnabled) return;
    this._ensureAudio().then(() => {
      const ac  = this.audioContext;
      if (!ac || ac.state !== 'running') return;
      const osc  = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, ac.currentTime);
      gain.gain.setValueAtTime(vol, ac.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + dur);
      osc.connect(gain); gain.connect(ac.destination);
      osc.start(ac.currentTime); osc.stop(ac.currentTime + dur);
    });
  }

  _playNotes(freqs, noteDur, type='sine', vol=0.13) {
    if (!this.soundEnabled) return;
    this._ensureAudio().then(() => {
      const ac = this.audioContext;
      if (!ac || ac.state !== 'running') return;
      const t0 = ac.currentTime;
      freqs.forEach((f, i) => {
        const start = t0 + i * noteDur;
        const osc  = ac.createOscillator();
        const gain = ac.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(f, start);
        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(vol, start + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + noteDur * 0.85);
        osc.connect(gain); gain.connect(ac.destination);
        osc.start(start); osc.stop(start + noteDur);
      });
    });
  }

  /* Intro celebration fanfare */
  _playIntroCelebration() {
    this._playNotes([523, 659, 784, 1047, 784, 1047, 1319], 0.11, 'triangle', 0.15);
  }

  /* Correct answer: upward arpeggio */
  _playCorrectSound() {
    this._playNotes([659, 784, 988, 1319], 0.1, 'sine', 0.14);
  }

  /* Wrong answer: descending buzz */
  _playWrongSound() {
    this._playNotes([330, 220, 165], 0.1, 'sawtooth', 0.08);
  }

  /* Game over jingle: sad descend */
  _playGameOverSound() {
    this._playNotes([523, 494, 440, 392, 349], 0.14, 'triangle', 0.12);
  }

  /* ============================================================
     QUIT GAME
     ============================================================ */
  async quitGame() {
    this.stopTimer();
    try {
      const res  = await fetch('/game/api/quit', { method: 'POST', headers: { 'Content-Type': 'application/json' } });
      const data = await res.json();
      window.location.href = data.redirect || '/dashboard';
    } catch (e) {
      window.location.href = '/dashboard';
    }
  }
}
