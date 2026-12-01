/* ТүсінМат — сыныптағы ойындар: арқан тартыс, топтық жарыс, спиннер.
   Сұрақтар банкі мен топтар #game-config ішінде келеді (views.card_game_play, core/games.py).
   Сыртқы кітапхана жоқ: дыбыс — WebAudio, конфетти — vendor/confetti, формула — KaTeX (app.js → renderMath). */
(function () {
  "use strict";

  var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------- Дыбыс (файлсыз, синтезатор) */
  var Sfx = {
    ctx: null,
    on: localStorage.getItem("tm-game-sound") !== "off",
    audio: function () {
      if (!this.on) return null;
      if (!this.ctx) {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        this.ctx = new AC();
      }
      if (this.ctx.state === "suspended") this.ctx.resume();
      return this.ctx;
    },
    tone: function (freq, start, dur, type, vol) {
      var ctx = this.audio();
      if (!ctx) return;
      var t = ctx.currentTime + (start || 0);
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = type || "triangle";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(vol || 0.16, t + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + dur + 0.05);
    },
    melody: function (notes, gap, dur) {
      var self = this;
      notes.forEach(function (f, i) { self.tone(f, i * gap, dur); });
    },
    tick: function () { this.tone(1500, 0, 0.035, "square", 0.04); },
    good: function () { this.melody([523, 659, 784, 1047], 0.08, 0.16); },
    bad: function () { this.tone(330, 0, 0.18, "sawtooth", 0.08); this.tone(220, 0.16, 0.32, "sawtooth", 0.08); },
    pull: function () { this.tone(160, 0, 0.14, "square", 0.1); this.tone(220, 0.1, 0.14, "square", 0.09); },
    bonus: function () { this.melody([784, 988, 1175, 1568], 0.07, 0.14); },
    fanfare: function () { this.melody([523, 659, 784, 1047, 784, 1047, 1319], 0.12, 0.24); },
    toggle: function () {
      this.on = !this.on;
      localStorage.setItem("tm-game-sound", this.on ? "on" : "off");
      return this.on;
    },
  };

  /* ---------------------------------------------------------- Ортақ көмекшілер */
  function readConfig() {
    var el = document.getElementById("game-config");
    return el ? JSON.parse(el.textContent) : { teams: [], bank: { categories: [] } };
  }

  function burst(x, big) {
    if (!window.confetti || reducedMotion) return;
    window.confetti({
      particleCount: big ? 180 : 70,
      spread: big ? 110 : 70,
      origin: { x: x === undefined ? 0.5 : x, y: big ? 0.5 : 0.65 },
      colors: ["#6366f1", "#f59e0b", "#10b981", "#ec4899", "#0ea5e9"],
    });
  }

  // Барлық ойынға ортақ күй мен әрекеттер (жоғарғы жолақ, жеңімпаз терезесі)
  function base(cfg) {
    return {
      cfg: cfg,
      teams: cfg.teams.map(function (t) { return Object.assign({ score: 0, streak: 0 }, t); }),
      sound: Sfx.on,
      result: null, // { title, ranking: [{name, emoji, score, medal}] }
      toggleSound: function () { this.sound = Sfx.toggle(); },
      fullscreen: function () {
        if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(function () {});
        else document.exitFullscreen().catch(function () {});
      },
      math: function () {
        var root = this.$root;
        this.$nextTick(function () { if (window.renderMath) window.renderMath(root); });
      },
      letter: function (k) { return "ABCDEF".charAt(k); },
      announce: function (title, unit) {
        var medals = ["🥇", "🥈", "🥉", "🏅"];
        var ranking = this.teams
          .map(function (t) { return { name: t.name, emoji: t.emoji, score: t.score, style: t.style }; })
          .sort(function (a, b) { return b.score - a.score; });
        ranking.forEach(function (r, i) { r.medal = medals[Math.min(i, 3)]; r.unit = unit || "ұпай"; });
        if (!title) {
          title = ranking.length > 1 && ranking[0].score === ranking[1].score
            ? "Тең түсті! Екі топ та жарайсыңдар! 🤝"
            : "Жеңімпаз — " + ranking[0].name + "! 🎉";
        }
        this.result = { title: title, ranking: ranking };
        Sfx.fanfare();
        burst(0.5, true);
        setTimeout(function () { burst(0.2); burst(0.8); }, 400);
      },
    };
  }

  // Жауап батырмасының түсі: жауап берілгенге дейін — ақ, кейін — дұрысы жасыл, таңдалған қатесі қызыл
  function optionClass(state, picked, correct, k) {
    if (state === "ask") return "bg-white hover:bg-amber-50 hover:-translate-y-0.5";
    if (k === correct) return "bg-emerald-500 text-white ring-emerald-600";
    if (k === picked) return "bg-rose-500 text-white ring-rose-600";
    return "bg-white opacity-45";
  }

  document.addEventListener("alpine:init", function () {
    var Alpine = window.Alpine;

    /* ---------------------------------------------------------- Сұрақтарды түзету (Ойындар беті) */
    Alpine.data("gameBankEditor", function () {
      return {
        data: { categories: [] },
        init: function () {
          var script = this.$el.querySelector('script[type="application/json"]');
          var raw = (script && JSON.parse(script.textContent)) || {};
          var self = this;
          this.data = {
            categories: (raw.categories || []).map(function (c) {
              return {
                name: c.name || "",
                icon: c.icon || "⭐",
                questions: (c.questions || []).map(function (q) {
                  var options = (q.options || []).slice(0, 3);
                  while (options.length < 3) options.push("");
                  return { question: q.question || "", options: options, correct_index: Number(q.correct_index) || 0, explanation: q.explanation || "", check: q.check || null };
                }),
              };
            }),
          };
          if (!this.data.categories.length) this.data.categories.push({ name: "", icon: "⭐", questions: [self.newQuestion()] });
        },
        newQuestion: function () { return { question: "", options: ["", "", ""], correct_index: 0, explanation: "", check: null }; },
      };
    });

    /* ---------------------------------------------------------- Арқан тартыс */
    Alpine.data("gameTug", function () {
      var cfg = readConfig();
      var LIMIT = 4; // арқан осынша қадам жылжыса — жеңіс
      var streams = [[], []];
      // Санаттар ретімен: 1-топ жұп, 2-топ тақ сұрақтарды алады — екеуіне де сол дағдылар, бірақ әртүрлі сандар
      cfg.bank.categories.forEach(function (c) { c.questions.forEach(function (q) { streams[(streams[0].length + streams[1].length) % 2].push(q); }); });
      var timers = [];
      function later(fn, ms) { timers.push(setTimeout(fn, ms)); }

      return Object.assign(base(cfg), {
        limit: LIMIT,
        step: 28 / LIMIT, // аренаның енінен пайыз: жеңіс сызығы ортадан 28% қашық
        pos: 0, // теріс — 1-топ жағына, оң — 2-топ жағына
        pulling: null,
        sides: [0, 1].map(function (i) { return { i: i, index: 0, picked: null, state: "ask", correct: 0 }; }),
        init: function () { this.math(); },
        total: function (side) { return streams[side.i].length; },
        q: function (side) { return streams[side.i][side.index] || null; },
        optionClass: function (side, k) { var q = this.q(side); return optionClass(side.state, side.picked, q ? q.correct_index : -1, k); },
        choose: function (side, k) {
          var q = this.q(side);
          if (this.result || side.state !== "ask" || !q) return;
          var self = this;
          side.picked = k;
          if (k === q.correct_index) {
            side.state = "good";
            side.correct += 1;
            this.teams[side.i].score += 1;
            this.pos += side.i === 0 ? -1 : 1;
            this.pulling = side.i;
            later(function () { self.pulling = null; }, 650);
            Sfx.pull();
            Sfx.good();
            if (Math.abs(this.pos) >= LIMIT) {
              later(function () { self.end(); }, 800);
            } else {
              later(function () { self.next(side); }, 1300);
            }
          } else {
            side.state = "bad";
            Sfx.bad();
            later(function () { self.next(side); }, 2800); // қате — айыппұл: келесі сұраққа кешірек өтеді
          }
          this.math();
        },
        next: function (side) {
          if (this.result) return;
          side.index += 1;
          side.picked = null;
          side.state = "ask";
          if (!this.q(this.sides[0]) && !this.q(this.sides[1])) this.end();
          this.math();
        },
        end: function () {
          if (this.result) return;
          if (this.pos === 0) return this.announce("Тең түсті! Арқан ортада қалды 🤝", "дұрыс");
          var winner = this.pos < 0 ? 0 : 1;
          this.announce("Арқанды «" + this.teams[winner].name + "» тартып алды! 🎉", "дұрыс");
        },
        restart: function () {
          timers.forEach(clearTimeout);
          timers = [];
          this.pos = 0;
          this.pulling = null;
          this.result = null;
          this.teams.forEach(function (t) { t.score = 0; });
          this.sides.forEach(function (s) { s.index = 0; s.picked = null; s.state = "ask"; s.correct = 0; });
          this.math();
        },
      });
    });

    /* ---------------------------------------------------------- Топтық жарыс */
    Alpine.data("gameRace", function () {
      var cfg = readConfig();
      var rounds = cfg.bank.categories;
      return Object.assign(base(cfg), {
        round: 0,
        total: rounds.length,
        states: [], // әр раундтағы әр топтың күйі — артқа оралса да сақталады
        init: function () { this.load(); },
        cat: function () { return rounds[this.round]; },
        load: function () {
          var n = this.teams.length;
          if (!this.states[this.round]) {
            this.states[this.round] = Array.from({ length: n }, function () { return { picked: null, state: "ask", open: false }; });
          }
          this.math();
        },
        col: function (i) { return (this.states[this.round] || [])[i] || { picked: null, state: "ask", open: false }; },
        q: function (i) { var qs = this.cat().questions; return qs[i % qs.length]; },
        optionClass: function (i, k) { var c = this.col(i); return optionClass(c.state, c.picked, this.q(i).correct_index, k); },
        gridClass: function () { return { 2: "md:grid-cols-2", 3: "md:grid-cols-3", 4: "md:grid-cols-2 xl:grid-cols-4" }[this.teams.length] || ""; },
        choose: function (i, k) {
          var c = this.col(i);
          if (c.state !== "ask") return;
          c.picked = k;
          c.open = true;
          if (k === this.q(i).correct_index) {
            c.state = "good";
            this.teams[i].score += 10;
            Sfx.good();
            burst((i + 0.5) / this.teams.length);
          } else {
            c.state = "bad";
            this.teams[i].score = Math.max(0, this.teams[i].score - 5);
            Sfx.bad();
          }
          this.math();
        },
        adjust: function (i, d) { this.teams[i].score = Math.max(0, this.teams[i].score + d); if (d > 0) Sfx.good(); },
        revealAll: function () { (this.states[this.round] || []).forEach(function (c) { c.open = true; }); this.math(); },
        next: function () {
          if (this.round < this.total - 1) { this.round += 1; this.load(); }
          else this.announce();
        },
        prev: function () { if (this.round > 0) { this.round -= 1; this.load(); } },
        restart: function () {
          this.round = 0;
          this.states = [];
          this.result = null;
          this.teams.forEach(function (t) { t.score = 0; });
          this.load();
        },
      });
    });

    /* ---------------------------------------------------------- Спиннер */
    var SECTOR_COLORS = ["#FF595E", "#FFCA3A", "#8AC926", "#1982C4", "#9B5DE5", "#F15BB5", "#FF924C", "#00BBF9"];
    var DARK_TEXT = { "#FFCA3A": 1, "#8AC926": 1, "#FF924C": 1, "#00BBF9": 1 };
    var BONUS = { bonus: true, name: "Бонус", icon: "🎁", points: 150, color: "#00BBF9" };

    function svgEscape(text) {
      return String(text).replace(/[&<>"]/g, function (ch) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]; });
    }

    Alpine.data("gameSpinner", function () {
      var cfg = readConfig();
      var cats = cfg.bank.categories;
      // Секторлар: санаттар (қиындығына қарай ұпайы өседі) + ортасында бір «Бонус»
      var sectors = cats.map(function (c, i) {
        return { index: i, name: c.name, icon: c.icon, points: Math.min(300, 100 + 50 * Math.floor(i / 2)), color: SECTOR_COLORS[i % SECTOR_COLORS.length] };
      });
      sectors.splice(Math.ceil(sectors.length / 2), 0, Object.assign({}, BONUS, { index: -1 }));
      var rotation = 0; // градус
      var used = cats.map(function () { return 0; });

      return Object.assign(base(cfg), {
        sectors: sectors,
        turn: 0,
        phase: "idle", // idle | spinning | question | bonus
        current: null, // { sector, question, picked, state }
        used: used,
        init: function () {
          var self = this;
          this.$nextTick(function () { self.draw(); });
        },
        draw: function () {
          var n = sectors.length;
          var a = 360 / n;
          var R = 186;
          var parts = [];
          sectors.forEach(function (s, i) {
            var start = (-90 + i * a) * Math.PI / 180;
            var end = (-90 + (i + 1) * a) * Math.PI / 180;
            var x1 = 200 + R * Math.cos(start), y1 = 200 + R * Math.sin(start);
            var x2 = 200 + R * Math.cos(end), y2 = 200 + R * Math.sin(end);
            var large = a > 180 ? 1 : 0;
            parts.push('<path d="M200 200 L' + x1.toFixed(2) + " " + y1.toFixed(2) + " A" + R + " " + R + " 0 " + large + " 1 " + x2.toFixed(2) + " " + y2.toFixed(2) + ' Z" fill="' + s.color + '" stroke="#1e1b4b" stroke-width="3"/>');
            var mid = -90 + (i + 0.5) * a;
            var fill = DARK_TEXT[s.color] ? "#1e1b4b" : "#ffffff";
            var name = s.name.length > 13 ? s.name.slice(0, 12) + "…" : s.name;
            parts.push(
              '<g transform="rotate(' + mid.toFixed(2) + ' 200 200)">' +
                '<text x="' + (200 + R * 0.8) + '" y="200" text-anchor="middle" dominant-baseline="central" font-size="30" transform="rotate(90 ' + (200 + R * 0.8) + ' 200)" font-family="Apple Color Emoji,Segoe UI Emoji,Noto Color Emoji,sans-serif">' + svgEscape(s.icon) + "</text>" +
                '<text x="' + (200 + R * 0.5) + '" y="200" text-anchor="middle" dominant-baseline="central" font-size="15" font-weight="800" fill="' + fill + '">' + svgEscape(name) + "</text>" +
              "</g>"
            );
          });
          for (var i = 0; i < n; i++) {
            var ang = (-90 + i * a) * Math.PI / 180;
            parts.push('<circle cx="' + (200 + 191 * Math.cos(ang)).toFixed(2) + '" cy="' + (200 + 191 * Math.sin(ang)).toFixed(2) + '" r="4.5" fill="#fef08a" stroke="#1e1b4b" stroke-width="2"/>');
          }
          this.$refs.rotor.innerHTML = parts.join("");
          this.$refs.rotor.setAttribute("transform", "rotate(" + rotation + " 200 200)");
        },
        sectorAt: function (deg) {
          var a = 360 / sectors.length;
          var local = ((-deg % 360) + 360) % 360; // тілше жоғарыда тұр
          return Math.floor(local / a) % sectors.length;
        },
        remaining: function (s) { return s.index < 0 ? null : cats[s.index].questions.length - this.used[s.index]; },
        left: function () { var self = this; return cats.reduce(function (sum, c, i) { return sum + c.questions.length - self.used[i]; }, 0); },
        spin: function () {
          if (this.phase !== "idle" || this.result) return;
          if (!this.left()) return this.announce();
          Sfx.audio(); // бірінші басуда браузер дыбысқа рұқсат береді
          var self = this;
          var startRot = rotation;
          var target = startRot + 360 * (5 + Math.random() * 2) + Math.random() * 360;
          var duration = reducedMotion ? 600 : 4200;
          var t0 = performance.now();
          var last = this.sectorAt(startRot);
          var rotor = this.$refs.rotor;
          this.phase = "spinning";
          function frame(now) {
            var p = Math.min(1, (now - t0) / duration);
            var eased = 1 - Math.pow(1 - p, 4);
            rotation = startRot + (target - startRot) * eased;
            rotor.setAttribute("transform", "rotate(" + rotation.toFixed(2) + " 200 200)");
            var idx = self.sectorAt(rotation);
            if (idx !== last) { last = idx; Sfx.tick(); }
            if (p < 1) requestAnimationFrame(frame);
            else { rotation = rotation % 360; self.land(sectors[idx]); }
          }
          requestAnimationFrame(frame);
        },
        land: function (sector) {
          if (sector.bonus) {
            var team = this.teams[this.turn];
            team.score += sector.points;
            this.current = { sector: sector };
            this.phase = "bonus";
            Sfx.bonus();
            burst(0.3);
            return;
          }
          // Санаттың сұрақтары біткен болса — сұрағы қалған көрші санат
          var index = sector.index;
          for (var k = 0; k < cats.length && used[index] >= cats[index].questions.length; k++) index = (index + 1) % cats.length;
          var s = sectors.filter(function (x) { return x.index === index; })[0];
          var question = cats[index].questions[used[index]];
          used[index] += 1;
          this.used = used.slice();
          this.current = { sector: s, question: question, picked: null, state: "ask" };
          this.phase = "question";
          this.math();
        },
        optionClass: function (k) { var c = this.current; return c && c.question ? optionClass(c.state, c.picked, c.question.correct_index, k) : ""; },
        choose: function (k) {
          var c = this.current;
          if (!c || c.state !== "ask") return;
          var team = this.teams[this.turn];
          c.picked = k;
          if (k === c.question.correct_index) {
            c.state = "good";
            team.streak += 1;
            c.earned = c.sector.points + (team.streak >= 3 ? 50 : 0);
            team.score += c.earned;
            Sfx.good();
            burst(0.5);
          } else {
            c.state = "bad";
            team.streak = 0;
            Sfx.bad();
          }
          this.math();
        },
        proceed: function () {
          this.current = null;
          this.phase = "idle";
          this.turn = (this.turn + 1) % this.teams.length;
          if (!this.left()) this.announce();
        },
        restart: function () {
          for (var i = 0; i < used.length; i++) used[i] = 0;
          this.used = used.slice();
          this.turn = 0;
          this.phase = "idle";
          this.current = null;
          this.result = null;
          this.teams.forEach(function (t) { t.score = 0; t.streak = 0; });
        },
      });
    });
    /* ---------------------------------------------------------- Телефонмен арқан тартыс: проектор (team_game.py) */
    function csrf() {
      var meta = document.querySelector('meta[name="csrf-token"]');
      return meta ? meta.content : "";
    }

    Alpine.data("gameHost", function () {
      var stateUrl = "";
      var controlUrl = "";
      var timer = null;
      var lastPull = 0;
      return {
        s: JSON.parse(document.getElementById("game-state").textContent),
        sound: Sfx.on,
        busy: false,
        pulling: null,
        showResult: true,
        celebrated: false,
        init: function () {
          var self = this;
          stateUrl = this.$el.dataset.stateUrl;
          controlUrl = this.$el.dataset.controlUrl;
          this.celebrated = this.s.state === "finished"; // бетті қайта ашқанда фанфара қайталанбайды
          timer = setInterval(function () { self.poll(); }, 1000);
          document.addEventListener("visibilitychange", function () { if (!document.hidden) self.poll(); });
        },
        destroy: function () { clearInterval(timer); },
        poll: function () {
          var self = this;
          fetch(stateUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (s) { if (s) self.apply(s); })
            .catch(function () {});
        },
        apply: function (s) {
          var self = this;
          var before = this.s.pos;
          this.s = s;
          if (s.state === "question" && s.pos !== before) {
            this.pulling = s.pos < before ? 0 : 1;
            setTimeout(function () { self.pulling = null; }, 650);
            if (Date.now() - lastPull > 500) { lastPull = Date.now(); Sfx.pull(); }
          }
          if (s.state === "finished" && !this.celebrated) {
            this.celebrated = true;
            this.showResult = true;
            Sfx.fanfare();
            burst(0.5, true);
            setTimeout(function () { burst(0.2); burst(0.8); }, 400);
          }
        },
        act: function (action) {
          var self = this;
          if (this.busy) return;
          this.busy = true;
          Sfx.audio(); // бірінші басуда браузер дыбысқа рұқсат береді
          fetch(controlUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify({ action: action }),
          })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (s) { if (s) self.apply(s); })
            .catch(function () {})
            .finally(function () { self.busy = false; });
        },
        shift: function () { return this.s.win ? (this.s.pos / this.s.win) * 28 : 0; },
        fmt: function (v) { return (Math.round(v * 10) / 10).toString().replace(".", ","); },
        toggleSound: function () { this.sound = Sfx.toggle(); },
        fullscreen: function () {
          if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(function () {});
          else document.exitFullscreen().catch(function () {});
        },
      };
    });

    /* ---------------------------------------------------------- Телефонмен арқан тартыс: оқушының телефоны */
    Alpine.data("gamePlayer", function () {
      var cfg = JSON.parse(document.getElementById("player-config").textContent);
      var timer = null;
      function shown(s) { return s.question ? Object.assign({ number: s.number }, s.question) : null; }
      return {
        s: cfg.state,
        // Көрсетіліп тұрған сұрақ бөлек сақталады: күй 1,5 с сайын жаңарғанда мәтін (және KaTeX формуласы) қайта жазылмайды
        q: shown(cfg.state),
        feedback: null, // { q, choice, correct, correct_index, explanation }
        sending: false,
        countdown: 0,
        init: function () {
          var self = this;
          this.math();
          timer = setInterval(function () { self.poll(); }, 1500);
          document.addEventListener("visibilitychange", function () { if (!document.hidden) self.poll(); });
        },
        destroy: function () { clearInterval(timer); },
        math: function () {
          var root = this.$root;
          this.$nextTick(function () { if (window.renderMath) window.renderMath(root); });
        },
        letter: function (k) { return "ABCDEF".charAt(k); },
        team: function () { return this.s.teams[this.s.team] || { name: "", emoji: "", style: { soft: "", ring: "", solid: "", text: "" } }; },
        cur: function () { return this.feedback ? this.feedback.q : this.q; },
        marker: function () { return this.s.win ? Math.max(3, Math.min(97, 50 + (this.s.pos / this.s.win) * 47)) : 50; },
        poll: function () {
          var self = this;
          if (this.sending || this.feedback) return;
          fetch(cfg.state_url, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (s) { if (s && !self.feedback && !self.sending) self.apply(s); })
            .catch(function () {});
        },
        apply: function (s) {
          var before = this.s;
          var changed = before.state !== s.state || (this.q && this.q.index) !== (s.question && s.question.index);
          this.s = s;
          if (changed) {
            this.q = shown(s);
            this.math();
          }
          if (before.state !== "finished" && s.state === "finished" && s.winner === s.team) burst(0.5, true);
        },
        optionClass: function (k) {
          var f = this.feedback;
          if (!f) return this.s.locked > 0 ? "bg-white opacity-60" : "bg-white active:bg-amber-50";
          return optionClass("done", f.choice, f.correct_index, k);
        },
        choose: function (k) {
          var self = this;
          var q = this.cur();
          if (!q || this.sending || this.feedback || this.s.locked > 0) return;
          this.sending = true;
          fetch(cfg.answer_url, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify({ q: q.index, choice: k }),
          })
            .then(function (r) { return r.json().then(function (body) { return { ok: r.ok, body: body }; }); })
            .then(function (res) {
              self.sending = false;
              if (!res.ok) {
                if (res.body && res.body.state) self.apply(res.body.state);
                return;
              }
              var r = res.body.result;
              self.feedback = { q: q, choice: k, correct: r.correct, correct_index: r.correct_index, explanation: r.explanation };
              if (navigator.vibrate) navigator.vibrate(r.correct ? 60 : [80, 60, 80]);
              self.math();
              var wait = r.correct ? 900 : r.cooldown * 1000;
              self.countdown = r.correct ? 0 : r.cooldown;
              var tick = r.correct ? null : setInterval(function () { self.countdown = Math.max(0, self.countdown - 1); }, 1000);
              setTimeout(function () {
                if (tick) clearInterval(tick);
                self.countdown = 0;
                self.feedback = null;
                self.apply(res.body.state);
                self.math();
                self.poll(); // арқанның жаңа орны мен үзілістің бітуі
              }, wait);
            })
            .catch(function () { self.sending = false; });
        },
      };
    });
  });
})();
