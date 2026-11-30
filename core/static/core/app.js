/* ТүсінМат — өз JavaScript кодымыз (графиктер, тест логикасы, шағын көмекшілер). */
(function () {
  "use strict";

  /* Қысқа хабарлама: window.toast("Сілтеме көшірілді") немесе HX-Trigger: {"toast": {...}} */
  window.toast = function (message, level) {
    window.dispatchEvent(new CustomEvent("toast", { detail: { message: message, level: level || "success" } }));
  };

  document.addEventListener("alpine:init", function () {
    window.Alpine.data("toaster", function () {
      return {
        items: [],
        nextId: 1,
        init: function () {
          var self = this;
          document.querySelectorAll("template[data-toast]").forEach(function (el) {
            self.add({ message: el.content.textContent.trim(), level: el.dataset.level });
            el.remove();
          });
        },
        add: function (detail) {
          if (!detail || !detail.message) return;
          var item = { id: this.nextId++, message: detail.message, level: detail.level || "success", visible: false };
          this.items.push(item);
          var self = this;
          requestAnimationFrame(function () {
            var found = self.items.find(function (t) { return t.id === item.id; });
            if (found) found.visible = true;
          });
          setTimeout(function () { self.remove(item.id); }, 4000);
        },
        remove: function (id) {
          var item = this.items.find(function (t) { return t.id === id; });
          if (!item) return;
          item.visible = false;
          var self = this;
          setTimeout(function () {
            self.items = self.items.filter(function (t) { return t.id !== id; });
          }, 250);
        },
      };
    });
  });

  /* Карточка генерациясы кезіндегі жүктелу индикаторы (Түсін → Көр → Тексер) */
  document.addEventListener("alpine:init", function () {
    window.Alpine.data("generator", function () {
      return {
        loading: false,
        stage: 0,
        seconds: 0,
        timer: null,
        start: function () {
          var self = this;
          this.loading = true;
          this.stage = 0;
          this.seconds = 0;
          clearInterval(this.timer);
          this.timer = setInterval(function () {
            self.seconds += 1;
            self.stage = self.seconds < 14 ? 0 : self.seconds < 30 ? 1 : 2;
          }, 1000);
        },
        reset: function () {
          clearInterval(this.timer);
          this.loading = false;
          this.stage = 0;
          this.seconds = 0;
        },
      };
    });
  });

  /* Есептің суреті: таңдау, сүйреп әкелу, Ctrl+V арқылы қою және алдын ала көру */
  document.addEventListener("alpine:init", function () {
    function firstImage(files) {
      return Array.prototype.find.call(files || [], function (f) { return /^image\//.test(f.type); }) || null;
    }
    function formatSize(bytes) {
      return bytes < 1024 * 1024 ? Math.max(1, Math.round(bytes / 1024)) + " КБ" : (bytes / 1024 / 1024).toFixed(1) + " МБ";
    }
    window.Alpine.data("imagePicker", function (maxMb) {
      return {
        preview: null,
        name: "",
        size: "",
        error: "",
        dragging: false,
        pick: function (e) {
          var file = e.target.files && e.target.files[0];
          if (file) this.show(file);
          else this.clear();
        },
        drop: function (e) {
          this.dragging = false;
          this.useFile(firstImage(e.dataTransfer && e.dataTransfer.files));
        },
        paste: function (e) {
          var file = firstImage(e.clipboardData && e.clipboardData.files);
          if (!file) return; // кәдімгі мәтін — әдеттегідей қойылады
          e.preventDefault();
          this.useFile(file);
        },
        useFile: function (file) {
          if (!file) {
            this.error = "Тек сурет файлын таңдаңыз (JPG, PNG, WEBP).";
            return;
          }
          var transfer = new DataTransfer();
          transfer.items.add(file);
          this.$refs.input.files = transfer.files;
          this.show(file);
        },
        show: function (file) {
          var error = "";
          if (/hei[cf]/i.test(file.type)) error = "HEIC пішімі қолданылмайды: суретті JPG ретінде сақтаңыз немесе скриншот жүктеңіз.";
          else if (!/^image\//.test(file.type)) error = "Тек сурет файлын таңдаңыз (JPG, PNG, WEBP).";
          else if (file.size > maxMb * 1024 * 1024) error = "Сурет тым үлкен: ең көбі " + maxMb + " МБ.";
          if (error) {
            this.clear();
            this.error = error;
            return;
          }
          this.error = "";
          if (this.preview) URL.revokeObjectURL(this.preview);
          this.preview = URL.createObjectURL(file);
          this.name = file.name || "Сурет";
          this.size = formatSize(file.size);
        },
        clear: function () {
          this.$refs.input.value = "";
          if (this.preview) URL.revokeObjectURL(this.preview);
          this.preview = null;
          this.name = "";
          this.size = "";
          this.error = "";
        },
      };
    });
  });

  /* HTMX жауабындағы HX-Trigger: {"toast": {...}} оқиғасы window-ға дейін көтеріліп,
     toaster-дің @toast.window тыңдаушысына өзі жетеді. */

  /* Формулалар: $...$ ішіндегі LaTeX-ті KaTeX арқылы көрсету */
  window.renderMath = function (root) {
    if (!window.renderMathInElement) return;
    window.renderMathInElement(root || document.body, {
      delimiters: [
        { left: "$$", right: "$$", display: true },
        { left: "$", right: "$", display: false },
      ],
      throwOnError: false,
    });
  };
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-math]").forEach(function (el) { window.renderMath(el); });
  });
  document.addEventListener("htmx:afterSwap", function (e) { window.renderMath(e.target); });

  /* Мәтінді көшіру (сілтеме, код) */
  window.copyText = function (text, okMessage) {
    function done() { window.toast(okMessage || "Көшірілді"); }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done);
    } else {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } finally { ta.remove(); }
    }
  };

  /* ------------------------------------------------------------ Ортақ көмекшілер */

  var COLORS = {
    violet: "#8b5cf6",
    violetDark: "#6d28d9",
    sky: "#0ea5e9",
    emerald: "#10b981",
    ink: "#0f172a",
    slate: "#64748b",
    grid: "#e2e8f0",
  };

  function readJson(root) {
    var s = root.querySelector('script[type="application/json"]');
    return s ? JSON.parse(s.textContent) : null;
  }

  function deepCopy(x) {
    return JSON.parse(JSON.stringify(x));
  }

  /* Сан: 2200 → «2 200», 4.4721 → «4,47» */
  function fmt(v) {
    if (v === null || v === undefined || !isFinite(v)) return "—";
    return (Math.round(v * 100) / 100).toLocaleString("ru-RU");
  }

  /* Шкала қадамы: шамамен 10 бөлік (1, 2, 5 × 10ⁿ) */
  function niceStep(range, parts) {
    var raw = Math.abs(range) / (parts || 10);
    if (!raw) return 1;
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var n = raw / mag;
    return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
  }

  /* Элемент көрінгенде (өлшемі 0-ден үлкен болғанда) бір рет шақырады — жасырын қойындыда сызба бұзылмауы үшін */
  function whenVisible(el, cb) {
    if (el.offsetWidth > 0 && el.offsetHeight > 0) {
      cb();
      return;
    }
    var ro = new ResizeObserver(function () {
      if (el.offsetWidth > 0 && el.offsetHeight > 0) {
        ro.disconnect();
        cb();
      }
    });
    ro.observe(el);
  }

  /* ЖИ жазған Python өрнегін JessieCode-қа (JSXGraph-тың қауіпсіз тіліне) аудару. eval() қолданылмайды. */
  function toJessie(expr) {
    return String(expr)
      .replace(/\*\*/g, "^")
      .replace(/[·×]/g, "*")
      .replace(/−/g, "-")
      .replace(/\bpi\b/g, "PI")
      .replace(/\bln\(/g, "log(");
  }

  var boardSeq = 0;
  function makeBoard(el, bbox, extra) {
    var JXG = window.JXG;
    if (!el.id) el.id = "jxg-board-" + ++boardSeq;
    JXG.Options.text.cssDefaultStyle = "font-family: 'Inter Variable', Inter, system-ui, sans-serif;";
    JXG.Options.text.highlightCssDefaultStyle = JXG.Options.text.cssDefaultStyle;
    JXG.Options.text.fontSize = 14;
    return JXG.JSXGraph.initBoard(
      el.id,
      Object.assign(
        {
          boundingbox: bbox,
          axis: false,
          keepAspectRatio: false,
          showCopyright: false,
          showNavigation: false,
          showInfobox: false,
          pan: { enabled: false },
          zoom: { enabled: false, wheel: false },
        },
        extra || {}
      )
    );
  }

  document.addEventListener("alpine:init", function () {
    var Alpine = window.Alpine;

    /* ---------------------------------------------------------- Қадамдық шешім */
    Alpine.data("steps", function (total) {
      return {
        shown: 1,
        total: total || 1,
        next: function () { if (this.shown < this.total) this.shown += 1; },
        all: function () { this.shown = this.total; },
        reset: function () { this.shown = 1; },
      };
    });

    /* ---------------------------------------------------------- Қойындылар */
    Alpine.data("tabs", function () {
      var order = ["understand", "see", "test"];
      var initial = location.hash.slice(1);
      return {
        tab: order.indexOf(initial) >= 0 ? initial : "understand",
        select: function (name) {
          this.tab = name;
          history.replaceState(null, "", "#" + name);
        },
        move: function (d) {
          var i = (order.indexOf(this.tab) + d + order.length) % order.length;
          this.select(order[i]);
          var btn = document.getElementById("tab-" + order[i]);
          if (btn) btn.focus();
        },
      };
    });

    /* ---------------------------------------------------------- Проектор режимі */
    Alpine.data("projector", function () {
      return {
        on: false,
        init: function () {
          var self = this;
          document.addEventListener("fullscreenchange", function () {
            if (!document.fullscreenElement && self.on) self.set(false);
          });
        },
        set: function (v) {
          this.on = v;
          document.documentElement.classList.toggle("projector", v);
        },
        toggle: function () {
          var v = !this.on;
          this.set(v);
          var root = document.documentElement;
          if (v && root.requestFullscreen) root.requestFullscreen().catch(function () {});
          if (!v && document.fullscreenElement) document.exitFullscreen().catch(function () {});
          window.scrollTo({ top: 0 });
        },
      };
    });

    /* ---------------------------------------------------------- Блок редакторы */
    var VISUAL_DEFAULTS = {
      function_graph: { functions: ["x"], x_range: [-5, 5], y_range: [-5, 5], points: [], x_label: "x", y_label: "y" },
      geometry: {
        points: [{ name: "A", x: 0, y: 0 }, { name: "B", x: 4, y: 0 }, { name: "C", x: 0, y: 3 }],
        segments: [{ a: "A", b: "B", label: "" }, { a: "B", b: "C", label: "" }, { a: "C", b: "A", label: "" }],
        circles: [],
        labels: [],
        right_angles: [{ a: "B", vertex: "A", b: "C" }],
      },
      number_line: { range: [-5, 5], points: [], intervals: [] },
      bar_chart: { labels: ["А", "Б"], values: [1, 2], unit: "" },
      solid_3d: { shape: "cube", base_sides: 4, a: 4, b: 4, height: 4, radius: 0, top: 0, points: [], segments: [], sections: [] },
      sequence: { kind: "arithmetic", first: 2, step: 3, count: 6, unit: "" },
      fraction: { part: 1, whole: 4, style: "pie", label: "" },
    };
    var SOLID_EXTRAS = ["points", "segments", "sections"];
    var EMPTY_CHECK = function () { return { expression: "", expected: "" }; };

    Alpine.data("blockEditor", function () {
      return {
        data: {},
        kind: "",
        fnText: "",
        visualText: "",
        init: function () {
          var d = readJson(this.$el);
          if (Array.isArray(d)) {
            this.kind = "test";
            d.forEach(function (q) {
              if (!q.check) q.check = EMPTY_CHECK();
              q.options = (q.options || []).concat(["", "", "", ""]).slice(0, 4);
            });
          } else if (d && d.steps) {
            this.kind = "understand";
            if (!d.check) d.check = EMPTY_CHECK();
            d.common_mistakes = d.common_mistakes || [];
            d.theory = d.theory || { definition: "", formulas: [] };
            d.theory.formulas = d.theory.formulas || [];
            d.problem = d.problem || "";
          } else {
            this.kind = "see";
            d = d || {};
            d.life_examples = (d.life_examples || []).map(function (ex) {
              var clean = { title: ex.title || "", text: ex.text || "", fact: ex.fact || "", scene: ex.scene ? normScene(ex.scene) : null };
              if (ex.picture) clean.picture = ex.picture; // ескі карточканың белгішесі
              return clean;
            });
            d.visual = d.visual || { type: "none", caption: "" };
            if (d.visual.type !== "none" && (!d.visual.data || typeof d.visual.data !== "object")) {
              d.visual.data = deepCopy(VISUAL_DEFAULTS[d.visual.type]);
            }
          }
          this.data = d;
          this.syncVisualText();
        },
        syncVisualText: function () {
          if (this.kind !== "see" || !this.data.visual.data) return;
          var vd = this.data.visual.data;
          this.fnText = (vd.functions || []).join("\n");
          if (this.data.visual.type === "solid_3d") {
            // 3D модель: өлшемдер — өрістерде, қосымша нүкте/кесінді/қима — JSON-да
            var extras = {};
            SOLID_EXTRAS.forEach(function (k) { extras[k] = vd[k] || []; });
            this.visualText = JSON.stringify(extras, null, 2);
          } else {
            this.visualText = JSON.stringify(vd, null, 2);
          }
        },
        changeVisualType: function () {
          var t = this.data.visual.type;
          if (t === "none") delete this.data.visual.data;
          else this.data.visual.data = deepCopy(VISUAL_DEFAULTS[t]);
          this.syncVisualText();
        },
        payload: function () {
          var d = deepCopy(this.data);
          if (this.kind === "see") {
            var t = d.visual.type;
            if (t === "function_graph") {
              d.visual.data.functions = this.fnText.split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
            } else if (t === "geometry" || t === "number_line") {
              try { d.visual.data = JSON.parse(this.visualText); } catch (e) { d.visual.data = "__invalid__"; }
            } else if (t === "solid_3d") {
              try {
                var extras = JSON.parse(this.visualText || "{}");
                SOLID_EXTRAS.forEach(function (k) { d.visual.data[k] = Array.isArray(extras[k]) ? extras[k] : []; });
              } catch (e) { d.visual.data = "__invalid__"; }
            }
          }
          return JSON.stringify(d);
        },
        add: function (list, item) { list.push(item); },
        remove: function (list, i) { list.splice(i, 1); },
        move: function (list, i, d) {
          var j = i + d;
          if (j < 0 || j >= list.length) return;
          var item = list.splice(i, 1)[0];
          list.splice(j, 0, item);
        },
        newScene: NEW_SCENE,
        newExample: function () { return { title: "", text: "", fact: "", scene: NEW_SCENE() }; },
        // Затты өшіргенде оған жалғанған сызықтар да кетеді, қалғандарының нөмірі жылжиды
        removeSceneItem: function (scene, i) {
          scene.items.splice(i, 1);
          scene.lines = scene.lines
            .filter(function (l) { return Number(l.start) !== i && Number(l.end) !== i; })
            .map(function (l) {
              l.start = Number(l.start) > i ? Number(l.start) - 1 : Number(l.start);
              l.end = Number(l.end) > i ? Number(l.end) - 1 : Number(l.end);
              return l;
            });
          var r = Number(scene.right_angle);
          scene.right_angle = r === i ? -1 : r > i ? r - 1 : r;
        },
        addSceneLine: function (scene) {
          var n = scene.items.length;
          scene.lines.push({ start: 0, end: n > 1 ? 1 : 0, label: "", style: "solid" });
        },
      };
    });

    /* Өмірлік мысалдың суреті (сахна) — core/scenes.py салады */
    function NEW_SCENE() {
      return { backdrop: "paper", items: [{ emoji: "⭐", label: "", x: 50, y: 50, size: "l" }], lines: [], right_angle: -1 };
    }
    function normScene(sc) {
      return {
        backdrop: sc.backdrop || "paper",
        items: (sc.items || []).map(function (it) {
          return { emoji: it.emoji || "", label: it.label || "", x: Number(it.x) || 0, y: Number(it.y) || 0, size: it.size || "m" };
        }),
        lines: (sc.lines || []).map(function (l) {
          return { start: Number(l.start) || 0, end: Number(l.end) || 0, label: l.label || "", style: l.style || "solid" };
        }),
        right_angle: sc.right_angle === undefined || sc.right_angle === null ? -1 : Number(sc.right_angle),
      };
    }

    // Өңдеу кезінде суретті серверден алдын ала көрсету (өзгерген соң 250 мс күтіп)
    Alpine.data("scenePreview", function () {
      var timer = null;
      var last = "";
      var url = "";
      return {
        svg: "",
        init: function () { url = this.$el.dataset.url; },
        load: function (scene, title) {
          var self = this;
          var body = JSON.stringify({ scene: scene, title: title || "" }); // барлық өрісті оқиды → кез келген өзгерісте қайта шақырылады
          if (!scene) { this.svg = ""; last = ""; return; }
          if (body === last) return;
          clearTimeout(timer);
          timer = setTimeout(function () {
            last = body;
            var meta = document.querySelector('meta[name="csrf-token"]');
            fetch(url, {
              method: "POST",
              credentials: "same-origin",
              headers: { "Content-Type": "application/json", "X-CSRFToken": meta ? meta.content : "" },
              body: body,
            })
              .then(function (r) { return r.ok ? r.text() : ""; })
              .then(function (html) { self.svg = html; })
              .catch(function () {});
          }, 250);
        },
      };
    });

    /* ---------------------------------------------------------- Функция графигі (жүгірткімен) */
    Alpine.data("functionGraph", function () {
      var board = null;
      var fns = [];
      return {
        x: 0, min: 0, max: 1, step: 1, xUnit: "", yUnit: "", ready: false, playing: false,
        fmt: fmt,
        /* ▶ Нүкте график бойымен басынан соңына дейін жүреді (тәуелділік қалай өзгеретінін көру үшін) */
        play: function () {
          var self = this;
          if (this.playing) { this.stop(); return; }
          this.playing = true;
          var start = null, duration = 4500, from = this.min, to = this.max;
          var tick = function (t) {
            if (!self.playing) return;
            if (start === null) start = t;
            var k = Math.min(1, (t - start) / duration);
            var raw = from + (to - from) * k;
            self.x = Math.round(raw / self.step) * self.step;
            if (k < 1) self.frame = requestAnimationFrame(tick);
            else self.playing = false;
          };
          this.frame = requestAnimationFrame(tick);
        },
        stop: function () {
          this.playing = false;
          if (this.frame) cancelAnimationFrame(this.frame);
        },
        init: function () {
          var self = this;
          var d = readJson(this.$el).data;
          this.min = d.x_range[0];
          this.max = d.x_range[1];
          this.step = niceStep(this.max - this.min, 20);
          this.xUnit = d.x_label || "";
          this.yUnit = d.y_label || "";
          this.x = d.points && d.points.length ? d.points[0].x : Math.round((this.min + this.max) / 2);
          whenVisible(this.$refs.board, function () {
            board = self.build(d);
            self.ready = true; // y мәтіні сызба дайын болғанда жаңарсын
          });
          this.$watch("x", function () { if (board) board.update(); });
        },
        build: function (d) {
          var self = this;
          var xr = d.x_range, yr = d.y_range;
          var px = (xr[1] - xr[0]) * 0.08, py = (yr[1] - yr[0]) * 0.1;
          // Сол жақта y осінің сандарына орын қалсын (тар сызбада, мысалы басып шығару парағында, қиылмауы үшін)
          var digits = Math.max(String(Math.round(Math.abs(yr[0]))).length + (yr[0] < 0 ? 1 : 0), String(Math.round(Math.abs(yr[1]))).length);
          var labelPx = digits * 8 + 14, boardW = this.$refs.board.clientWidth || 600;
          var pxLeft = Math.max(px, (labelPx * (xr[1] - xr[0] + px)) / Math.max(boardW - labelPx, 100));
          // Сол жақ жиекке түскен бөлгіштерге (мысалы, «−2 км») жазу қойылмайды
          var xTickText = function (tick, zero, value) {
            var v = typeof value === "number" ? value : tick.usrCoords[1];
            if (xr[0] >= 0 && v < xr[0] - 1e-9) return "";
            return String(Math.round(v * 1000) / 1000).replace("-", "−");
          };
          var b = makeBoard(this.$refs.board, [xr[0] - pxLeft, yr[1] + py, xr[1] + px, yr[0] - py], {
            axis: true,
            defaultAxes: {
              x: { name: d.x_label || "x", withLabel: true, label: { position: "rt", offset: [-8, 14], anchorX: "right" }, strokeColor: COLORS.slate, ticks: { strokeColor: COLORS.grid, label: { fontSize: 12, strokeColor: COLORS.slate }, generateLabelText: xTickText } },
              y: { name: d.y_label || "y", withLabel: true, label: { position: "rt", offset: [8, -6] }, strokeColor: COLORS.slate, ticks: { strokeColor: COLORS.grid, label: { fontSize: 12, strokeColor: COLORS.slate } } },
            },
          });
          var palette = [COLORS.violet, COLORS.sky, COLORS.emerald];
          fns = [];
          (d.functions || []).forEach(function (expr, i) {
            try {
              var f = b.jc.snippet(toJessie(expr), true, "x", false);
              f(xr[0]);
              fns.push(f);
              b.create("functiongraph", [f, xr[0], xr[1]], { strokeColor: palette[i % 3], strokeWidth: 3, highlight: false });
            } catch (e) {
              console.warn("Функцияны салу мүмкін болмады:", expr, e);
            }
          });
          (d.points || []).forEach(function (p) {
            b.create("point", [p.x, p.y], {
              name: p.label || "", fixed: true, size: 4, fillColor: "#fff", strokeColor: COLORS.violetDark, strokeWidth: 2,
              highlight: false, showInfobox: false, label: { offset: [8, 14], fontSize: 14, strokeColor: COLORS.ink },
            });
          });
          if (fns.length) {
            var f0 = fns[0];
            var gx = function () { return self.x; };
            var gy = function () { return f0(self.x); };
            var x0 = xr[0] <= 0 && xr[1] >= 0 ? 0 : xr[0];
            var y0 = yr[0] <= 0 && yr[1] >= 0 ? 0 : yr[0];
            var dashed = { dash: 2, strokeColor: COLORS.slate, strokeWidth: 1.5, highlight: false, fixed: true, point1: { visible: false }, point2: { visible: false } };
            b.create("segment", [[gx, y0], [gx, gy]], dashed);
            b.create("segment", [[x0, gy], [gx, gy]], dashed);
            b.create("point", [gx, gy], { name: "", fixed: true, size: 6, fillColor: COLORS.emerald, strokeColor: "#fff", strokeWidth: 2, highlight: false, showInfobox: false });
          }
          return b;
        },
        yText: function () {
          if (!this.ready || !fns.length) return "—";
          try { return fmt(fns[0](this.x)); } catch (e) { return "—"; }
        },
      };
    });

    /* ---------------------------------------------------------- Геометриялық сызба (нүктелерді сүйреуге болады) */
    Alpine.data("geometryBoard", function () {
      var board = null;
      var data = null;
      return {
        moved: false,
        init: function () {
          var self = this;
          data = readJson(this.$el).data;
          whenVisible(this.$refs.board, function () { self.build(); });
        },
        build: function () {
          var self = this;
          var JXG = window.JXG;
          if (board) { JXG.JSXGraph.freeBoard(board); board = null; }
          var xs = [], ys = [];
          data.points.forEach(function (p) { xs.push(p.x); ys.push(p.y); });
          var byName = {};
          data.points.forEach(function (p) { byName[p.name] = p; });
          (data.circles || []).forEach(function (c) {
            var o = byName[c.center];
            if (o) { xs.push(o.x - c.r, o.x + c.r); ys.push(o.y - c.r, o.y + c.r); }
          });
          (data.labels || []).forEach(function (l) { xs.push(l.x); ys.push(l.y); });
          var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
          var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
          var size = Math.max(maxX - minX, maxY - minY, 1);
          var pad = size * 0.2;
          board = makeBoard(this.$refs.board, [minX - pad, maxY + pad, maxX + pad, minY - pad], { keepAspectRatio: true });

          var P = {};
          var cx = 0, cy = 0;
          data.points.forEach(function (p) { cx += p.x / data.points.length; cy += p.y / data.points.length; });
          data.points.forEach(function (p) {
            // Нүкте атын фигураның сыртына қарай орналастырамыз
            var dx = p.x - cx, dy = p.y - cy, len = Math.hypot(dx, dy) || 1;
            var offset = [Math.round((dx / len) * 16) - (dx < 0 ? 8 : 0), Math.round((dy / len) * 16) + (dy < 0 ? -4 : 4)];
            P[p.name] = board.create("point", [p.x, p.y], {
              name: p.name, size: 6, fillColor: COLORS.violet, strokeColor: "#fff", strokeWidth: 2, showInfobox: false,
              highlightFillColor: COLORS.violetDark, label: { offset: offset, fontSize: 18, strokeColor: COLORS.ink },
            });
            P[p.name].on("drag", function () { self.moved = true; });
          });
          var dist = function (a, b) { return Math.hypot(a.X() - b.X(), a.Y() - b.Y()); };

          // ЖИ кейде кесіндінің атын (a, b, c) өлшемінің дәл қасына бөлек жазады — екеуі бір-бірінің үстіне түседі.
          // Мұндай қысқа жазуды кесіндінің өз жазуына қосамыз: «b = 8 см».
          var freeLabels = (data.labels || []).slice();
          var segName = {};
          (data.segments || []).forEach(function (s, idx) {
            var A = byName[s.a], B = byName[s.b];
            if (!A || !B) return;
            var mx = (A.x + B.x) / 2, my = (A.y + B.y) / 2;
            var best = -1, bestD = size * 0.18;
            freeLabels.forEach(function (l, li) {
              if (!l || String(l.text || "").trim().length > 3) return;
              var d = Math.hypot(l.x - mx, l.y - my);
              if (d < bestD) { bestD = d; best = li; }
            });
            if (best >= 0) { segName[idx] = String(freeLabels[best].text).trim(); freeLabels[best] = null; }
          });

          (data.segments || []).forEach(function (s, idx) {
            var A = P[s.a], B = P[s.b];
            if (!A || !B) return;
            board.create("segment", [A, B], { strokeColor: COLORS.violetDark, strokeWidth: 3, highlight: false, fixed: true });
            var original = dist(A, B);
            // label: «8 см», «b = 8 см», «?» немесе бос
            var m = /^\s*(?:([^=]{1,12}?)\s*=\s*)?(-?[\d.,]+)?\s*(.*)$/.exec(s.label || "");
            var name = (m[1] || segName[idx] || "").trim();
            var unit = m[2] ? m[3].trim() : "";
            var shown = m[1] || !name ? s.label || "" : name + " = " + (s.label || "?");
            if (!s.label && name) shown = name;
            var offset = size * 0.06;
            var normal = function () {
              var mx = (A.X() + B.X()) / 2, my = (A.Y() + B.Y()) / 2;
              var nx = -(B.Y() - A.Y()), ny = B.X() - A.X();
              var len = Math.hypot(nx, ny) || 1;
              nx /= len; ny /= len;
              if ((mx - cx) * nx + (my - cy) * ny < 0) { nx = -nx; ny = -ny; }
              return [mx, my, nx, ny];
            };
            var pos = function () {
              var n = normal();
              return [n[0] + n[2] * offset, n[1] + n[3] * offset];
            };
            // Жазу кесіндінің сыртқы жағына қарай «өседі» — ұзын жазу («c = 10 см») сызықтың үстіне түспейді
            var n0 = normal();
            var anchorX = n0[2] > 0.3 ? "left" : n0[2] < -0.3 ? "right" : "middle";
            var anchorY = n0[3] > 0.3 ? "bottom" : n0[3] < -0.3 ? "top" : "middle";
            board.create("text", [
              function () { return pos()[0]; },
              function () { return pos()[1]; },
              function () {
                var L = dist(A, B);
                if (Math.abs(L - original) < 1e-9 && shown) return shown;
                return (name ? name + " = " : "") + fmt(L) + (unit ? " " + unit : "");
              },
            ], { anchorX: anchorX, anchorY: anchorY, fontSize: 15, strokeColor: COLORS.ink, fixed: true, highlight: false });
          });

          (data.circles || []).forEach(function (c) {
            if (!P[c.center]) return;
            board.create("circle", [P[c.center], c.r], { strokeColor: COLORS.sky, strokeWidth: 2, fillColor: COLORS.sky, fillOpacity: 0.08, highlight: false, fixed: true });
          });
          (data.right_angles || []).forEach(function (r) {
            if (!P[r.a] || !P[r.vertex] || !P[r.b]) return;
            board.create("nonreflexangle", [P[r.a], P[r.vertex], P[r.b]], {
              radius: size * 0.08, orthoType: "square", name: "", withLabel: false,
              fillColor: COLORS.emerald, fillOpacity: 0.18, strokeColor: COLORS.emerald, highlight: false, fixed: true,
            });
          });
          freeLabels.forEach(function (l) {
            if (l) board.create("text", [l.x, l.y, l.text], { fontSize: 15, strokeColor: COLORS.ink, fixed: true, highlight: false });
          });
        },
        reset: function () {
          this.moved = false;
          this.build();
        },
      };
    });

    /* ---------------------------------------------------------- Сан түзуі */
    Alpine.data("numberLine", function () {
      return {
        init: function () {
          var self = this;
          var d = readJson(this.$el).data;
          whenVisible(this.$refs.board, function () { self.build(d); });
        },
        build: function (d) {
          var a = d.range[0], b = d.range[1];
          var pad = (b - a) * 0.08 || 1;
          var board = makeBoard(this.$refs.board, [a - pad, 1.4, b + pad, -1.4]);
          board.create("axis", [[0, 0], [1, 0]], {
            strokeColor: COLORS.ink, highlight: false, fixed: true,
            ticks: { ticksDistance: niceStep(b - a, 10), insertTicks: false, minorTicks: 0, majorHeight: 12, strokeColor: COLORS.ink, drawLabels: true, label: { offset: [-4, -18], fontSize: 13, strokeColor: COLORS.slate } },
          });
          var endpoint = function (x, closed, color) {
            board.create("point", [x, 0], { name: "", size: 5, fillColor: closed ? color : "#fff", strokeColor: color, strokeWidth: 2.5, fixed: true, highlight: false, showInfobox: false });
          };
          (d.intervals || []).forEach(function (iv) {
            var s = iv.start === null ? a - pad : iv.start;
            var e = iv.end === null ? b + pad : iv.end;
            board.create("segment", [[s, 0], [e, 0]], {
              strokeColor: COLORS.violet, strokeWidth: 8, strokeOpacity: 0.55, highlight: false, fixed: true,
              firstArrow: iv.start === null, lastArrow: iv.end === null, point1: { visible: false }, point2: { visible: false },
            });
            if (iv.start !== null) endpoint(iv.start, iv.start_closed, COLORS.violetDark);
            if (iv.end !== null) endpoint(iv.end, iv.end_closed, COLORS.violetDark);
          });
          (d.points || []).forEach(function (p) {
            board.create("point", [p.x, 0], {
              name: p.label || "", size: 5, fillColor: p.filled ? COLORS.sky : "#fff", strokeColor: COLORS.sky, strokeWidth: 2.5,
              fixed: true, highlight: false, showInfobox: false, label: { offset: [-6, 20], fontSize: 15, strokeColor: COLORS.ink },
            });
          });
        },
      };
    });

    /* ---------------------------------------------------------- Бағаналы диаграмма (Chart.js) */
    var valueLabels = {
      id: "valueLabels",
      afterDatasetsDraw: function (chart, args, options) {
        var meta = chart.getDatasetMeta(0);
        var suffix = (options && options.suffix) || "";
        if (!meta || meta.data.length > 12) return;
        var ctx = chart.ctx;
        ctx.save();
        ctx.fillStyle = "#334155";
        ctx.font = "600 13px 'Inter Variable', Inter, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        meta.data.forEach(function (bar, i) {
          ctx.fillText(fmt(chart.data.datasets[0].data[i]) + suffix, bar.x, bar.y - 6);
        });
        ctx.restore();
      },
    };

    Alpine.data("barChart", function () {
      var chart = null;
      return {
        init: function () {
          var d = readJson(this.$el).data;
          var canvas = this.$refs.canvas;
          whenVisible(canvas.parentElement, function () {
            var unit = d.unit || "";
            chart = new window.Chart(canvas, {
              type: "bar",
              data: {
                labels: d.labels,
                datasets: [{ data: d.values, backgroundColor: COLORS.violet, hoverBackgroundColor: COLORS.violetDark, borderRadius: 4, borderSkipped: "start", maxBarThickness: 64, categoryPercentage: 0.7 }],
              },
              options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: { padding: { top: 24 } },
                animation: { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 700 },
                plugins: {
                  legend: { display: false },
                  tooltip: { callbacks: { label: function (c) { return fmt(c.parsed.y) + (unit ? " " + unit : ""); } } },
                },
                scales: {
                  x: { grid: { display: false }, ticks: { color: COLORS.slate, font: { size: 13 } } },
                  y: { beginAtZero: true, grid: { color: COLORS.grid }, border: { display: false }, ticks: { color: COLORS.slate }, title: { display: !!unit, text: unit, color: COLORS.slate } },
                },
              },
              plugins: [valueLabels],
            });
          });
        },
        destroy: function () { if (chart) chart.destroy(); },
      };
    });

    /* ---------------------------------------------------------- Оқушы тесті: бір экранда бір сұрақ */
    function csrfToken() {
      var meta = document.querySelector('meta[name="csrf-token"]');
      return meta ? meta.content : "";
    }

    Alpine.data("quiz", function () {
      return {
        i: 0,
        answers: [],
        results: [],
        mode: "practice",
        url: "",
        busy: false,
        init: function () {
          var d = readJson(this.$el);
          this.answers = d.answers;
          this.results = d.results;
          this.mode = d.mode;
          this.url = d.answer_url;
          var first = this.answers.indexOf(null);
          this.i = first === -1 ? Math.max(0, this.answers.length - 1) : first;
        },
        answeredCount: function () {
          return this.answers.filter(function (a) { return a !== null; }).length;
        },
        progress: function () {
          return this.answers.length ? Math.round((100 * this.answeredCount()) / this.answers.length) : 0;
        },
        /* «correct» — дұрыс нұсқа, «wrong» — оқушы таңдаған қате нұсқа */
        mark: function (q, j) {
          var a = this.answers[q], r = this.results[q];
          if (a === null || !r || r.correct === undefined) return "";
          if (j === r.correct_index) return "correct";
          if (j === a) return "wrong";
          return "";
        },
        optionClass: function (q, j) {
          var a = this.answers[q], m = this.mark(q, j);
          if (a === null) return "bg-white ring-slate-200 hover:bg-indigo-50/60 hover:ring-indigo-400 active:scale-[0.99]";
          if (m === "correct") return "bg-emerald-50 ring-2 ring-emerald-500 font-semibold text-emerald-900 animate-pop-in";
          if (m === "wrong") return "bg-rose-50 ring-2 ring-rose-400 text-rose-900 animate-pop-in";
          if (j === a) return "bg-indigo-50 ring-2 ring-indigo-500 font-semibold text-indigo-900";
          return "bg-white ring-slate-200 opacity-60";
        },
        letterClass: function (q, j) {
          var a = this.answers[q], m = this.mark(q, j);
          if (m === "correct") return "bg-emerald-500 text-white";
          if (m === "wrong") return "bg-rose-500 text-white";
          if (a !== null && j === a) return "bg-indigo-600 text-white";
          return "bg-slate-100 text-slate-600 group-hover:bg-indigo-100 group-hover:text-indigo-700";
        },
        choose: function (q, j) {
          var self = this;
          if (this.answers[q] !== null || this.busy) return;
          this.busy = true;
          this.answers[q] = j;
          fetch(this.url, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
            body: JSON.stringify({ q: q, choice: j }),
          })
            .then(function (r) {
              return r.json().then(function (body) {
                if (!r.ok) throw new Error(body.error || "");
                return body;
              });
            })
            .then(function (res) { self.results[q] = res; })
            .catch(function (e) {
              self.answers[q] = null;
              window.toast(e && e.message ? e.message : "Байланыс үзілді. Қайта басып көріңіз.", "error");
            })
            .finally(function () { self.busy = false; });
        },
      };
    });

    /* ---------------------------------------------------------- Нәтиже дөңгелегі + конфетти (80%-дан жоғары) */
    Alpine.data("resultRing", function (target) {
      return {
        target: target,
        shown: 0,
        init: function () {
          var self = this;
          if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            this.shown = target;
            return;
          }
          var start = null;
          var step = function (t) {
            if (start === null) start = t;
            var p = Math.min(1, (t - start) / 1200);
            self.shown = Math.round(target * (1 - Math.pow(1 - p, 3)));
            if (p < 1) requestAnimationFrame(step);
            else self.celebrate();
          };
          requestAnimationFrame(step);
        },
        celebrate: function () {
          if (this.target < 80 || !window.confetti) return;
          var opts = { disableForReducedMotion: true, colors: ["#0ea5e9", "#8b5cf6", "#10b981", "#f59e0b", "#6366f1"] };
          window.confetti(Object.assign({ particleCount: 140, spread: 80, origin: { y: 0.35 } }, opts));
          setTimeout(function () { window.confetti(Object.assign({ particleCount: 70, angle: 60, spread: 60, origin: { x: 0 } }, opts)); }, 250);
          setTimeout(function () { window.confetti(Object.assign({ particleCount: 70, angle: 120, spread: 60, origin: { x: 1 } }, opts)); }, 400);
        },
      };
    });

    /* ---------------------------------------------------------- Тірі нәтижелер: әр 3 секунд сайын */
    Alpine.data("liveResults", function (url) {
      var chart = null;
      var timer = null;
      var seen = {};
      var fresh = {};
      return {
        data: null,
        full: false,
        init: function () {
          var self = this;
          var initial = this.$el.querySelector("#initial-results");
          if (initial) {
            this.data = JSON.parse(initial.textContent);
            this.data.students.forEach(function (s) { seen[s.id] = true; });
          }
          this.$nextTick(function () { self.drawChart(); });
          this.poll();
          timer = setInterval(function () { if (!document.hidden) self.poll(); }, 3000);
        },
        destroy: function () { clearInterval(timer); },
        poll: function () {
          var self = this;
          fetch(url, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) {
              if (!d) return;
              d.students.forEach(function (s) {
                if (!seen[s.id]) { seen[s.id] = true; fresh[s.id] = Date.now(); }
              });
              self.data = d;
              self.drawChart();
            })
            .catch(function () {});
        },
        isNew: function (id) { return !!fresh[id] && Date.now() - fresh[id] < 2500; },
        levelName: function (l) { return { A: "А", B: "В", C: "С" }[l] || l; },
        duration: function (sec) {
          if (sec === null || sec === undefined) return "—";
          var m = Math.floor(sec / 60), s = sec % 60;
          return m ? m + " мин " + s + " с" : s + " с";
        },
        drawChart: function () {
          var canvas = this.$refs.chart;
          if (!canvas || !window.Chart || !this.data) return;
          var labels = this.data.questions.map(function (q) { return String(q.n); });
          var values = this.data.questions.map(function (q) { return q.percent; });
          if (chart) {
            chart.data.labels = labels;
            chart.data.datasets[0].data = values;
            chart.update();
            return;
          }
          chart = new window.Chart(canvas, {
            type: "bar",
            data: { labels: labels, datasets: [{ data: values, backgroundColor: "#6366f1", hoverBackgroundColor: "#4f46e5", borderRadius: 4, borderSkipped: "start", maxBarThickness: 48, categoryPercentage: 0.7 }] },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              animation: { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 600 },
              layout: { padding: { top: 22 } },
              plugins: {
                legend: { display: false },
                valueLabels: { suffix: "%" },
                tooltip: { callbacks: { title: function (items) { return items[0].label + "-сұрақ"; }, label: function (c) { return c.parsed.y + "%"; } } },
              },
              scales: {
                y: { min: 0, max: 100, grid: { color: COLORS.grid }, border: { display: false }, ticks: { color: COLORS.slate, stepSize: 25, callback: function (v) { return v + "%"; } } },
                x: { grid: { display: false }, ticks: { color: COLORS.slate } },
              },
            },
            plugins: [valueLabels],
          });
        },
      };
    });
  });

  /* ---------------------------------------------------------- 3D модель: кеңістік фигуралары (Three.js)
     Фигура дөңес болғандықтан, бетіндегі нүкте тек оны қамтитын бет камераға қараса ғана көрінеді.
     Осы ереже бойынша әр қыр мен кесінді көрінетін (тұтас) және көрінбейтін (пунктир) бөліктерге бөлінеді —
     оқулықтағы сызба сияқты. Төбе аттары ai.solid_names()-пен бірдей. */
  var SOLID_LETTERS = "ABCDEFGH";
  var SOLID_STYLE = {
    edge: { color: 0x1e1b4b, hidden: 0x64748b, r: 0.0065 },
    accent: { color: 0xea580c, hidden: 0xf97316, r: 0.0085 },
    section: { color: 0xb45309, hidden: 0xd97706, r: 0.007 },
  };

  function whenThree(cb) {
    if (window.THREE) cb();
    else window.addEventListener("load", function () { if (window.THREE) cb(); });
  }

  /* Фигураның геометриясы: нүктелер, беттер (көрінуді тексеруге), қырлар, сызықтар, белгілер */
  function buildSolid(d) {
    var T = window.THREE;
    var V = function (x, y, z) { return new T.Vector3(x, y, z); };
    var shape = d.shape;
    var P = {};
    var surfaces = [];
    var edges = [];
    var mesh = null;
    var named = [];
    var flat = false;
    var h = d.height, r = d.radius;
    var eps = 1e-5 * Math.max(d.a || 0, d.b || 0, h || 0, r || 0, d.top || 0, 1e-9);

    function planar(verts) {
      var n = new T.Vector3().subVectors(verts[1], verts[0]).cross(new T.Vector3().subVectors(verts[2], verts[0])).normalize();
      return { n: n, d: n.dot(verts[0]), verts: verts };
    }

    if (["cube", "cuboid", "prism", "pyramid", "truncated_pyramid"].indexOf(shape) >= 0) {
      flat = true;
      var n = shape === "cube" || shape === "cuboid" ? 4 : d.base_sides;
      var a = d.a;
      var b = shape === "cube" ? a : (d.b > 0 ? d.b : a);
      if (shape === "cube") h = a;
      var base = [];
      if (n === 4 && Math.abs(b - a) > 1e-9) {
        base = [V(-a / 2, 0, b / 2), V(a / 2, 0, b / 2), V(a / 2, 0, -b / 2), V(-a / 2, 0, -b / 2)];
      } else {
        var R = a / (2 * Math.sin(Math.PI / n));
        var t0 = Math.PI / 2 + Math.PI / n;
        for (var k = 0; k < n; k++) {
          var ang = t0 - (k * 2 * Math.PI) / n;
          base.push(V(R * Math.cos(ang), 0, R * Math.sin(ang)));
        }
      }
      var letters = SOLID_LETTERS.slice(0, n).split("");
      letters.forEach(function (L, i) { P[L] = base[i]; named.push(L); });
      P.O = V(0, 0, 0);
      var faces = [base.slice().reverse()];
      if (shape === "pyramid") {
        P.S = V(0, h, 0);
        named.push("S");
        base.forEach(function (p, i) {
          var q = base[(i + 1) % n];
          faces.push([p, q, P.S]);
          edges.push([letters[i], letters[(i + 1) % n]], [letters[i], "S"]);
        });
      } else {
        var s = shape === "truncated_pyramid" ? d.top / a : 1;
        var top = base.map(function (p) { return V(p.x * s, h, p.z * s); });
        letters.forEach(function (L, i) { P[L + "1"] = top[i]; named.push(L + "1"); });
        P.O1 = V(0, h, 0);
        faces.push(top.slice());
        base.forEach(function (p, i) {
          var j = (i + 1) % n;
          faces.push([p, base[j], top[j], top[i]]);
          edges.push([letters[i], letters[j]], [letters[i] + "1", letters[j] + "1"], [letters[i], letters[i] + "1"]);
        });
      }
      surfaces = faces.map(function (f) {
        var pl = planar(f);
        return { contains: function (q) { return Math.abs(pl.n.dot(q) - pl.d) < eps; }, normal: function () { return pl.n; } };
      });
      // Беттердің үшбұрыштары (әр бет тегіс түспен боялуы үшін индекссіз)
      var pos = [];
      faces.forEach(function (f) {
        for (var i = 1; i < f.length - 1; i++) pos.push(f[0].x, f[0].y, f[0].z, f[i].x, f[i].y, f[i].z, f[i + 1].x, f[i + 1].y, f[i + 1].z);
      });
      mesh = new T.BufferGeometry();
      mesh.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
      mesh.computeVertexNormals();
    } else if (shape === "sphere") {
      P.O = V(0, 0, 0); P.A = V(-r, 0, 0); P.B = V(r, 0, 0); P.N = V(0, r, 0);
      named.push("O");
      surfaces = [{
        contains: function (q) { return Math.abs(q.length() - r) < eps; },
        normal: function (q) { return q.clone().normalize(); },
      }];
      mesh = new T.SphereGeometry(r, 64, 40);
    } else {
      // Айналу денелері: табан радиусы r0 (y = 0), жоғарғы радиус r1 (y = h)
      var r0 = r, r1 = shape === "cylinder" ? r : shape === "cone" ? 0 : d.top;
      P.O = V(0, 0, 0); P.A = V(-r0, 0, 0); P.B = V(r0, 0, 0);
      named.push("O");
      if (shape === "cone") { P.S = V(0, h, 0); named.push("S"); }
      else { P.O1 = V(0, h, 0); P.A1 = V(-r1, h, 0); P.B1 = V(r1, h, 0); }
      var k2 = (r0 - r1) / h;
      surfaces.push({ contains: function (q) { return Math.abs(q.y) < eps; }, normal: function () { return V(0, -1, 0); } });
      if (r1 > 0) surfaces.push({ contains: function (q) { return Math.abs(q.y - h) < eps; }, normal: function () { return V(0, 1, 0); } });
      surfaces.push({
        contains: function (q) { return Math.abs(Math.hypot(q.x, q.z) - (r0 - k2 * q.y)) < eps; },
        normal: function (q) {
          var rho = Math.hypot(q.x, q.z);
          if (rho < 1e-9) return V(0, 1, 0);
          return V(q.x / rho, k2, q.z / rho).normalize();
        },
      });
      mesh = new T.CylinderGeometry(r1, r0, h, 72, 1);
      mesh.translate(0, h / 2, 0);
    }

    // Мұғалім/ЖИ қосқан нүктелер: кесінді бойында, a-дан b-ға қарай t үлесі
    var extraNames = [];
    (d.points || []).forEach(function (p) {
      if (P[p.name]) return; // бар төбені қайта анықтауға болмайды (сервер де тексереді)
      if (P[p.a] && P[p.b]) { P[p.name] = P[p.a].clone().lerp(P[p.b], p.t); extraNames.push(p.name); }
    });

    var edgeKey = {};
    edges.forEach(function (e) { edgeKey[e[0] + "|" + e[1]] = edgeKey[e[1] + "|" + e[0]] = true; });

    var box = new T.Box3();
    Object.keys(P).forEach(function (k2) { box.expandByPoint(P[k2]); });
    if (shape === "sphere") box.expandByPoint(V(0, -r, 0)).expandByPoint(V(0, 0, r)).expandByPoint(V(0, 0, -r));
    if (["cylinder", "cone", "truncated_cone"].indexOf(shape) >= 0) box.expandByPoint(V(0, 0, r)).expandByPoint(V(0, 0, -r));
    var center = box.getCenter(new T.Vector3());
    var size = 0;
    Object.keys(P).forEach(function (k2) { size = Math.max(size, P[k2].distanceTo(center)); });
    if (shape !== "sphere" && flat === false) size = Math.max(size, Math.hypot(r, h / 2));
    if (shape === "sphere") size = r;

    return { shape: shape, P: P, surfaces: surfaces, edges: edges, edgeKey: edgeKey, mesh: mesh, flat: flat,
      named: named, extraNames: extraNames, center: center, size: size || 1, h: h, r: r,
      r1: shape === "cylinder" ? r : shape === "truncated_cone" ? d.top : 0 };
  }

  /* Нүкте көріне ме: оны қамтитын бет камераға қараса ғана (фигура дөңес) */
  function solidPointVisible(model, q, cam) {
    var toCam = new window.THREE.Vector3().subVectors(cam, q);
    for (var i = 0; i < model.surfaces.length; i++) {
      var s = model.surfaces[i];
      if (s.contains(q) && s.normal(q).dot(toCam) > 1e-9) return true;
    }
    return false;
  }

  /* Сызықтарды жуан түтікшелерден жинау (WebGL сызығы 1 пиксель ғана) */
  function TubeBuilder() {
    this.pos = [];
  }
  TubeBuilder.prototype.tube = function (p, q, radius) {
    var T = window.THREE;
    var dir = new T.Vector3().subVectors(q, p);
    if (dir.lengthSq() < 1e-18) return;
    dir.normalize();
    var u = Math.abs(dir.y) < 0.9 ? new T.Vector3(0, 1, 0) : new T.Vector3(1, 0, 0);
    u.cross(dir).normalize();
    var v = new T.Vector3().crossVectors(dir, u);
    var ring = [];
    for (var i = 0; i < 6; i++) {
      var ang = (i / 6) * Math.PI * 2;
      ring.push(u.clone().multiplyScalar(Math.cos(ang) * radius).add(v.clone().multiplyScalar(Math.sin(ang) * radius)));
    }
    for (var j = 0; j < 6; j++) {
      var o1 = ring[j], o2 = ring[(j + 1) % 6];
      var a1 = p.clone().add(o1), a2 = p.clone().add(o2), b1 = q.clone().add(o1), b2 = q.clone().add(o2);
      this.pos.push(a1.x, a1.y, a1.z, b1.x, b1.y, b1.z, b2.x, b2.y, b2.z, a1.x, a1.y, a1.z, b2.x, b2.y, b2.z, a2.x, a2.y, a2.z);
    }
  };
  TubeBuilder.prototype.joint = function (p, radius) {
    // Сызықтар түйіскен жердегі кішкентай октаэдр — бұрыштар тесік болмауы үшін
    var e = [[radius, 0, 0], [-radius, 0, 0], [0, radius, 0], [0, -radius, 0], [0, 0, radius], [0, 0, -radius]];
    var f = [[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]];
    var pos = this.pos;
    f.forEach(function (t) { t.forEach(function (i) { pos.push(p.x + e[i][0], p.y + e[i][1], p.z + e[i][2]); }); });
  };
  TubeBuilder.prototype.geometry = function () {
    var g = new window.THREE.BufferGeometry();
    g.setAttribute("position", new window.THREE.Float32BufferAttribute(this.pos, 3));
    return g;
  };

  function solidLabelNode(text, kind) {
    var el = document.createElement("span");
    el.className = kind === "point" ? "solid-label solid-label-point" : "solid-label solid-label-size";
    var m = /^(.*?)(\d+)$/.exec(text);
    if (kind === "point" && m && m[1]) {
      el.appendChild(document.createTextNode(m[1]));
      var sub = document.createElement("sub");
      sub.textContent = m[2];
      el.appendChild(sub);
    } else {
      el.textContent = text;
    }
    return el;
  }

  document.addEventListener("alpine:init", function () {
    Alpine.data("solid3d", function () {
      var ctx = null; // Three.js объектілері Alpine реактивтілігінен тыс сақталады
      var VIEWS = {
        space: { theta: 0.55, phi: 1.12 },
        front: { theta: 0, phi: Math.PI / 2 },
        top: { theta: 0, phi: 0.0001 },
        side: { theta: Math.PI / 2, phi: Math.PI / 2 },
      };
      return {
        failed: false,
        rotating: false,
        view: "space",
        init: function () {
          var self = this;
          var visual = readJson(this.$el);
          whenThree(function () {
            whenVisible(self.$refs.stage, function () { self.setup(visual.data); });
          });
        },
        setup: function (data) {
          var T = window.THREE;
          var self = this;
          var renderer;
          // Басып шығару парағында WebGL суреті сақталуы керек (әйтпесе қағазға бос шығады)
          var printMode = !!this.$el.closest(".print-sheet");
          try {
            renderer = new T.WebGLRenderer({ canvas: this.$refs.canvas, antialias: true, alpha: true, preserveDrawingBuffer: printMode });
          } catch (e) {
            this.failed = true;
            return;
          }
          var model = buildSolid(data);
          renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
          renderer.outputColorSpace = T.SRGBColorSpace;
          var scene = new T.Scene();
          var camera = new T.PerspectiveCamera(32, 1, model.size * 0.05, model.size * 40);
          scene.add(camera);
          scene.add(new T.AmbientLight(0xffffff, 1.6));
          var light = new T.DirectionalLight(0xffffff, 2.2);
          light.position.set(1.5, 2, 3);
          camera.add(light);

          var faceMat = new T.MeshPhongMaterial({
            color: 0xa78bfa, transparent: true, opacity: 0.3, side: T.DoubleSide, depthWrite: false,
            flatShading: model.flat, shininess: 40, specular: 0x333333,
          });
          scene.add(new T.Mesh(model.mesh, faceMat));

          // Қималар: жартылай мөлдір сары көпбұрыш
          var sections = [];
          (data.sections || []).forEach(function (sec) {
            var pts = sec.points.map(function (nm) { return model.P[nm]; }).filter(Boolean);
            if (pts.length < 3) return;
            var pos = [];
            for (var i = 1; i < pts.length - 1; i++) pos.push(pts[0].x, pts[0].y, pts[0].z, pts[i].x, pts[i].y, pts[i].z, pts[i + 1].x, pts[i + 1].y, pts[i + 1].z);
            var g = new T.BufferGeometry();
            g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
            scene.add(new T.Mesh(g, new T.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.42, side: T.DoubleSide, depthWrite: false })));
            sections.push(pts);
          });

          // Тұрақты сызықтар: қырлар, шеңберлер, қосымша кесінділер, қима шекаралары
          var lines = [];
          var seg = function (p, q, pieces) {
            var out = [];
            for (var i = 0; i <= pieces; i++) out.push(p.clone().lerp(q, i / pieces));
            return out;
          };
          // Шеңбер: көрінуі хорданың ортасымен емес, доғаның өз нүктесімен тексеріледі (mids)
          var circle = function (y, rad) {
            var out = [], mids = [];
            for (var i = 0; i <= 128; i++) {
              var ang = (i / 128) * Math.PI * 2, mid = ((i + 0.5) / 128) * Math.PI * 2;
              out.push(new T.Vector3(rad * Math.cos(ang), y, rad * Math.sin(ang)));
              if (i < 128) mids.push(new T.Vector3(rad * Math.cos(mid), y, rad * Math.sin(mid)));
            }
            out.mids = mids;
            return out;
          };
          model.edges.forEach(function (e) { lines.push({ pts: seg(model.P[e[0]], model.P[e[1]], 1), style: "edge", joints: true }); });
          if (model.shape === "sphere") lines.push({ pts: circle(0, model.r), style: "edge" });
          else if (!model.flat) {
            lines.push({ pts: circle(0, model.r), style: "edge" });
            if (model.r1 > 0) lines.push({ pts: circle(model.h, model.r1), style: "edge" });
          }
          var labels = [];
          var used = {};
          (data.segments || []).forEach(function (s) {
            var p = model.P[s.a], q = model.P[s.b];
            if (!p || !q) return;
            used[s.a] = used[s.b] = true;
            if (!model.edgeKey[s.a + "|" + s.b]) lines.push({ pts: seg(p, q, 40), style: "accent" });
            if (s.label) labels.push({ text: s.label, pos: p.clone().lerp(q, 0.5), kind: "size" });
          });
          sections.forEach(function (pts) {
            pts.forEach(function (p, i) { lines.push({ pts: seg(p, pts[(i + 1) % pts.length], 40), style: "section" }); });
          });
          (data.sections || []).forEach(function (sec) { sec.points.forEach(function (nm) { used[nm] = true; }); });
          (data.points || []).forEach(function (p) { used[p.name] = used[p.a] = used[p.b] = true; });

          // Нүкте аттары: көпжақтың барлық төбесі, қалғандары — есепте қолданылса
          var dots = [];
          Object.keys(model.P).forEach(function (nm) {
            var isVertex = model.named.indexOf(nm) >= 0;
            if (!isVertex && !used[nm]) return;
            labels.push({ text: nm, pos: model.P[nm], kind: "point" });
            // Көпжақтың төбелері мен конус ұшына нүкте қойылмайды (қырлар түйіседі), қалғандарына қойылады
            var corner = model.flat ? isVertex : nm === "S";
            if (!corner) dots.push(model.P[nm]);
          });
          var dotGeo = new T.SphereGeometry(model.size * 0.018, 14, 10);
          var dotMat = new T.MeshBasicMaterial({ color: 0x1e1b4b });
          dots.forEach(function (p) { var m = new T.Mesh(dotGeo, dotMat); m.position.copy(p); scene.add(m); });

          var labelLayer = this.$refs.labels;
          labelLayer.textContent = "";
          labels.forEach(function (l) { l.el = solidLabelNode(l.text, l.kind); labelLayer.appendChild(l.el); });

          var lineMats = {};
          Object.keys(SOLID_STYLE).forEach(function (k) {
            lineMats[k] = new T.MeshBasicMaterial({ color: SOLID_STYLE[k].color });
            lineMats[k + "_h"] = new T.MeshBasicMaterial({ color: SOLID_STYLE[k].hidden, transparent: true, opacity: 0.9 });
          });
          var lineMeshes = [];

          ctx = {
            renderer: renderer, scene: scene, camera: camera, model: model, lines: lines, labels: labels,
            lineMats: lineMats, lineMeshes: lineMeshes, target: model.center.clone(),
            theta: VIEWS.space.theta, phi: VIEWS.space.phi, radius: model.size * 4.4,
            dirty: true, frame: 0, pointers: {}, pinch: 0, faceMat: faceMat, dotGeo: dotGeo, printMode: printMode,
          };

          this.bindControls();
          ctx.ro = new ResizeObserver(function () { self.resize(); });
          ctx.ro.observe(this.$refs.stage);
          this.resize();
          ctx.radius = model.size * 4.4 * (ctx.fit || 1);
          this.placeCamera();
        },

        /* Камераға қарай көрінетін/көрінбейтін бөліктерді қайта жинау */
        rebuildLines: function () {
          var T = window.THREE;
          var m = ctx.model, cam = ctx.camera.position;
          var size = m.size;
          var builders = {};
          Object.keys(SOLID_STYLE).forEach(function (k) { builders[k] = new TubeBuilder(); builders[k + "_h"] = new TubeBuilder(); });
          var dash = size * 0.055, gap = size * 0.04, period = dash + gap;

          var drawLine = function (pts, style, forceVisible, joints) {
            var mids = pts.mids;
            var st = SOLID_STYLE[style];
            var rad = st.r * size, radH = rad * 0.75;
            var s = 0;
            for (var i = 0; i < pts.length - 1; i++) {
              var p = pts[i], q = pts[i + 1];
              var len = p.distanceTo(q);
              var mid = mids ? mids[i] : p.clone().lerp(q, 0.5);
              var visible = forceVisible || solidPointVisible(m, mid, cam);
              if (visible) {
                builders[style].tube(p, q, rad);
                if (joints || i > 0) builders[style].joint(p, rad);
                if (joints) builders[style].joint(q, rad);
              } else {
                // Пунктир: үзінділердің орны сызық бойындағы қашықтыққа байланған (айналдырғанда «жыбырламайды»)
                var k0 = Math.floor(s / period);
                for (var k = k0; k * period < s + len; k++) {
                  var a0 = Math.max(k * period, s), a1 = Math.min(k * period + dash, s + len);
                  if (a1 > a0) builders[style + "_h"].tube(p.clone().lerp(q, (a0 - s) / len), p.clone().lerp(q, (a1 - s) / len), radH);
                }
              }
              s += len;
            }
          };
          ctx.lines.forEach(function (l) { drawLine(l.pts, l.style, false, l.joints); });

          // Айналу денелерінің контуры (жасаушылар) камераға байланысты есептеледі
          if (!m.flat) {
            var phi0 = Math.atan2(cam.z, cam.x), rhoC = Math.hypot(cam.x, cam.z);
            if (m.shape === "sphere") {
              var dist = cam.length();
              if (dist > m.r) {
                var c = cam.clone().multiplyScalar((m.r * m.r) / (dist * dist));
                var rs = m.r * Math.sqrt(1 - (m.r * m.r) / (dist * dist));
                var w = cam.clone().normalize();
                var u = Math.abs(w.y) < 0.9 ? new T.Vector3(0, 1, 0) : new T.Vector3(1, 0, 0);
                u.cross(w).normalize();
                var v = new T.Vector3().crossVectors(w, u);
                var outline = [];
                for (var i = 0; i <= 128; i++) {
                  var ang = (i / 128) * Math.PI * 2;
                  outline.push(c.clone().add(u.clone().multiplyScalar(Math.cos(ang) * rs)).add(v.clone().multiplyScalar(Math.sin(ang) * rs)));
                }
                drawLine(outline, "edge", true);
              }
            } else {
              var r0 = m.r, r1 = m.r1, h = m.h, k2 = (r0 - r1) / h;
              var cosv = (r0 - k2 * cam.y) / rhoC;
              if (rhoC > 1e-9 && Math.abs(cosv) <= 1) {
                [1, -1].forEach(function (sgn) {
                  var th = phi0 + sgn * Math.acos(cosv);
                  var p = new T.Vector3(r0 * Math.cos(th), 0, r0 * Math.sin(th));
                  var q = new T.Vector3(r1 * Math.cos(th), h, r1 * Math.sin(th));
                  drawLine([p, q], "edge", true, true);
                });
              }
            }
          }

          ctx.lineMeshes.forEach(function (mesh) { ctx.scene.remove(mesh); mesh.geometry.dispose(); });
          ctx.lineMeshes = [];
          Object.keys(builders).forEach(function (k) {
            if (!builders[k].pos.length) return;
            var mesh = new T.Mesh(builders[k].geometry(), ctx.lineMats[k]);
            ctx.scene.add(mesh);
            ctx.lineMeshes.push(mesh);
          });
        },

        placeLabels: function () {
          var T = window.THREE;
          var stage = this.$refs.stage;
          var w = stage.clientWidth, hgt = stage.clientHeight;
          var cam = ctx.camera;
          var c = ctx.target.clone().project(cam);
          var cx = (c.x * 0.5 + 0.5) * w, cy = (-c.y * 0.5 + 0.5) * hgt;
          ctx.labels.forEach(function (l) {
            var p = l.pos.clone().project(cam);
            var x = (p.x * 0.5 + 0.5) * w, y = (-p.y * 0.5 + 0.5) * hgt;
            var dx = x - cx, dy = y - cy, len = Math.hypot(dx, dy);
            if (len < 1) { dx = 0; dy = -1; len = 1; }
            var off = l.kind === "point" ? 15 : 20;
            x += (dx / len) * off;
            y += (dy / len) * off;
            l.el.style.transform = "translate(" + x.toFixed(1) + "px," + y.toFixed(1) + "px) translate(-50%,-50%)";
            l.el.style.visibility = p.z > 1 ? "hidden" : "visible";
          });
        },

        render: function () {
          if (!ctx) return;
          if (ctx.dirty) { this.rebuildLines(); ctx.dirty = false; }
          ctx.renderer.render(ctx.scene, ctx.camera);
          this.placeLabels();
          if (ctx.printMode) this.snapshot();
        },
        /* Басып шығаруға: канвасты суретке (img) ауыстыру — кез келген браузер қағазға дұрыс шығарады */
        snapshot: function () {
          var canvas = this.$refs.canvas;
          if (!canvas.width || !canvas.height) return;
          var img = this.$refs.stage.querySelector("img.solid-snapshot");
          if (!img) {
            img = document.createElement("img");
            img.className = "solid-snapshot block h-full w-full";
            img.alt = "";
            canvas.parentNode.insertBefore(img, canvas);
            canvas.style.display = "none";
          }
          img.src = canvas.toDataURL("image/png");
        },
        requestRender: function () {
          var self = this;
          if (!ctx || ctx.frame) return;
          ctx.frame = requestAnimationFrame(function () { ctx.frame = 0; self.render(); });
        },
        placeCamera: function () {
          var c = ctx;
          c.phi = Math.min(Math.PI - 0.0001, Math.max(0.0001, c.phi));
          var sp = Math.sin(c.phi);
          c.camera.position.set(
            c.target.x + c.radius * sp * Math.sin(c.theta),
            c.target.y + c.radius * Math.cos(c.phi),
            c.target.z + c.radius * sp * Math.cos(c.theta)
          );
          c.camera.up.set(0, 1, 0);
          if (c.phi < 0.001) c.camera.up.set(-Math.sin(c.theta), 0, -Math.cos(c.theta));
          c.camera.lookAt(c.target);
          c.dirty = true;
          this.requestRender();
        },
        resize: function () {
          if (!ctx) return;
          var stage = this.$refs.stage;
          var w = stage.clientWidth, h = stage.clientHeight;
          if (!w || !h) return;
          ctx.renderer.setSize(w, h, false);
          ctx.camera.aspect = w / h;
          // Тар экранда (телефон) фигура толық сыюы үшін алыстаймыз
          ctx.fit = w / h < 1 ? 1 / Math.max(w / h, 0.6) : 1;
          ctx.camera.updateProjectionMatrix();
          ctx.dirty = true;
          this.requestRender();
        },
        setView: function (name) {
          if (!ctx) return;
          this.stopRotate();
          var v = VIEWS[name];
          ctx.theta = v.theta;
          ctx.phi = v.phi;
          ctx.radius = ctx.model.size * 4.4 * (ctx.fit || 1);
          this.view = name;
          this.placeCamera();
        },
        rotateBy: function (dTheta, dPhi) {
          ctx.theta += dTheta;
          ctx.phi += dPhi;
          this.view = "";
          this.placeCamera();
        },
        zoomBy: function (factor) {
          var s = ctx.model.size;
          ctx.radius = Math.min(s * 10, Math.max(s * 1.7, ctx.radius * factor));
          this.placeCamera();
        },
        toggleRotate: function () {
          if (this.rotating) { this.stopRotate(); return; }
          if (!ctx) return;
          var self = this;
          this.rotating = true;
          this.view = "";
          var step = function () {
            if (!self.rotating || !ctx) return;
            ctx.theta += 0.008;
            self.placeCamera();
            ctx.spin = requestAnimationFrame(step);
          };
          ctx.spin = requestAnimationFrame(step);
        },
        stopRotate: function () {
          this.rotating = false;
          if (ctx && ctx.spin) { cancelAnimationFrame(ctx.spin); ctx.spin = 0; }
        },
        bindControls: function () {
          var self = this;
          var el = this.$refs.canvas;
          var ptrs = ctx.pointers;
          el.addEventListener("pointerdown", function (e) {
            el.setPointerCapture(e.pointerId);
            ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
            self.stopRotate();
            el.classList.add("cursor-grabbing");
          });
          el.addEventListener("pointermove", function (e) {
            var p = ptrs[e.pointerId];
            if (!p) return;
            var ids = Object.keys(ptrs);
            if (ids.length === 1) {
              self.rotateBy(-(e.clientX - p.x) * 0.009, -(e.clientY - p.y) * 0.009);
            } else if (ids.length === 2) {
              var other = ptrs[ids[0] == e.pointerId ? ids[1] : ids[0]];
              var before = Math.hypot(p.x - other.x, p.y - other.y);
              var after = Math.hypot(e.clientX - other.x, e.clientY - other.y);
              if (before > 0 && after > 0) self.zoomBy(before / after);
            }
            p.x = e.clientX;
            p.y = e.clientY;
          });
          var up = function (e) {
            delete ptrs[e.pointerId];
            if (!Object.keys(ptrs).length) el.classList.remove("cursor-grabbing");
          };
          el.addEventListener("pointerup", up);
          el.addEventListener("pointercancel", up);
          el.addEventListener("wheel", function (e) {
            e.preventDefault();
            self.zoomBy(Math.exp(e.deltaY * 0.0012));
          }, { passive: false });
          el.addEventListener("dblclick", function () { self.setView("space"); });
          // Пернелер JS арқылы (Alpine-ның @keydown атрибуты PDF-ке айналдыруды бұзады — XML-де жарамсыз)
          this.$refs.stage.addEventListener("keydown", function (e) { self.key(e); });
        },
        key: function (e) {
          if (!ctx) return;
          var map = { ArrowLeft: [0.15, 0], ArrowRight: [-0.15, 0], ArrowUp: [0, 0.12], ArrowDown: [0, -0.12] };
          if (map[e.key]) { e.preventDefault(); this.stopRotate(); this.rotateBy(map[e.key][0], map[e.key][1]); }
          else if (e.key === "+" || e.key === "=") { e.preventDefault(); this.zoomBy(0.85); }
          else if (e.key === "-") { e.preventDefault(); this.zoomBy(1.18); }
        },
        destroy: function () {
          if (!ctx) return;
          this.stopRotate();
          if (ctx.frame) cancelAnimationFrame(ctx.frame);
          if (ctx.ro) ctx.ro.disconnect();
          ctx.scene.traverse(function (o) { if (o.geometry) o.geometry.dispose(); });
          ctx.renderer.dispose();
          ctx.renderer.forceContextLoss();
          ctx = null;
        },
      };
    });
  });

  /* ---------------------------------------------------------- Басып шығару парағын PDF ретінде жүктеу
     html-to-image парақты суретке айналдырады, jsPDF оны A4 беттерге орналастырады. Кітапханалар тек
     «Жүктеу» басылғанда жүктеледі. Негізгі парақ — бірінші бет(тер), жауап кілті — жаңа беттен. */
  var scriptPromises = {};
  function loadScript(src) {
    if (!scriptPromises[src]) {
      scriptPromises[src] = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = src;
        s.onload = resolve;
        s.onerror = function () { delete scriptPromises[src]; reject(new Error("Жүктелмеді: " + src)); };
        document.head.appendChild(s);
      });
    }
    return scriptPromises[src];
  }

  var A4_W = 210, A4_H = 297, A4_MARGIN = 12;

  /* Суретке керек емес түйіндер: скрипттер және жасырын басқару элементтері. Соңғыларында Alpine-ның
     @click, :class атрибуттары бар — html-to-image парақты XML ретінде жинағанда олар суретті бұзады. */
  function keepForPdf(node) {
    if (node.nodeType !== 1) return true;
    if (node.tagName === "SCRIPT" || node.tagName === "NOSCRIPT") return false;
    if (node.classList.contains("visual-controls")) return false;
    for (var i = 0; i < node.attributes.length; i++) {
      var name = node.attributes[i].name;
      if (name.charAt(0) === "@" || name.charAt(0) === ":") return false;
    }
    return true;
  }

  /* Бет шекарасына жақын ақ жолды іздейміз — мәтін жолы ортасынан кесілмеуі үшін */
  function whiteRowAbove(canvas, bottom, searchPx) {
    var top = Math.max(0, bottom - searchPx);
    var data = canvas.getContext("2d").getImageData(0, top, canvas.width, bottom - top).data;
    for (var row = bottom - top - 1; row >= 0; row--) {
      var white = true;
      for (var i = row * canvas.width * 4, end = i + canvas.width * 4; i < end; i += 16) {
        if (data[i] < 245 || data[i + 1] < 245 || data[i + 2] < 245) { white = false; break; }
      }
      if (white) return top + row;
    }
    return bottom;
  }

  /* Суретті A4 беттерге бөліп қою. x, width — мм; firstTop/nextTop — беттің жоғарғы жиегі (мм) */
  function addCanvasPages(pdf, canvas, x, widthMm, firstTop, nextTop, newPageFirst) {
    var pxPerMm = canvas.width / widthMm;
    var y = 0, page = 0;
    while (canvas.height - y > pxPerMm * 2) {
      var topMm = page === 0 ? firstTop : nextTop;
      var room = Math.floor((A4_H - topMm - (page === 0 && firstTop === 0 ? 0 : A4_MARGIN)) * pxPerMm);
      var h = Math.min(room, canvas.height - y);
      if (y + h < canvas.height) h = whiteRowAbove(canvas, y + h, Math.round(30 * pxPerMm)) - y || h;
      var part = document.createElement("canvas");
      part.width = canvas.width;
      part.height = h;
      part.getContext("2d").drawImage(canvas, 0, y, canvas.width, h, 0, 0, canvas.width, h);
      if (page > 0 || newPageFirst) pdf.addPage();
      pdf.addImage(part.toDataURL("image/jpeg", 0.92), "JPEG", x, topMm, widthMm, h / pxPerMm, undefined, "FAST");
      y += h;
      page += 1;
    }
  }

  async function sheetToPdf(sheet, libs) {
    await Promise.all(libs.map(loadScript));
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    var h2i = window.htmlToImage;
    var pdf = new window.jspdf.jsPDF({ orientation: "portrait", unit: "mm", format: "a4", compress: true });
    var base = { pixelRatio: 2, backgroundColor: "#ffffff" };
    // Парақтың өз жиегі (padding 12 мм) бар, сондықтан бірінші бет жиексіз қойылады.
    // Жауап кілті бөлек беттен басталады: негізгі парақты суретке алғанда оны уақытша жасырамыз
    // (әйтпесе сурет биіктігіне оның орны да кіріп, бос бет шығады).
    var answers = sheet.querySelector(".sheet-answers");
    var main;
    if (answers) answers.style.display = "none";
    try {
      main = await h2i.toCanvas(sheet, Object.assign({}, base, { style: { margin: "0", boxShadow: "none" }, filter: keepForPdf }));
    } finally {
      if (answers) answers.style.display = "";
    }
    addCanvasPages(pdf, main, 0, A4_W, 0, A4_MARGIN, false);
    if (answers) {
      var key = await h2i.toCanvas(answers, Object.assign({}, base, { style: { paddingTop: "0" } }, { filter: keepForPdf }));
      addCanvasPages(pdf, key, A4_MARGIN, A4_W - 2 * A4_MARGIN, A4_MARGIN, A4_MARGIN, true);
    }
    return pdf;
  }
  window.sheetToPdf = function (libs) { return sheetToPdf(document.querySelector(".print-sheet"), libs); };

  document.addEventListener("alpine:init", function () {
    Alpine.data("sheetPdf", function (filename) {
      return {
        busy: false,
        download: async function () {
          if (this.busy) return;
          this.busy = true;
          try {
            var pdf = await window.sheetToPdf(JSON.parse(this.$el.dataset.libs));
            pdf.save(filename);
          } catch (e) {
            console.error(e);
            alert("PDF жасау мүмкін болмады. «Басып шығару / PDF» батырмасын қолданып, «PDF ретінде сақтау» таңдаңыз.");
          } finally {
            this.busy = false;
          }
        },
      };
    });
  });

  /* ---------------------------------------------------------- Тірі викторина
     Мұғалімнің проекторы (liveHost) және оқушының телефоны (livePlayer). WebSocket жоқ: екеуі де
     серверден күйді 1–1,5 с сайын сұрайды. Дұрыс жауап сервер «reveal» күйіне өткенде ғана келеді. */
  var LIVE_COLORS = ["bg-sky-500", "bg-violet-500", "bg-amber-500", "bg-emerald-500"];
  var LIVE_LEVELS = { A: "А деңгей · базалық", B: "В деңгей · орта", C: "С деңгей · жоғары" };

  function liveCsrf() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }
  function livePost(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": liveCsrf() },
      body: JSON.stringify(body),
      credentials: "same-origin",
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { d.__status = r.status; return d; });
    });
  }
  function fmtPoints(v) {
    return Number(v || 0).toLocaleString("ru-RU");
  }
  function burstConfetti() {
    if (!window.confetti || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    window.confetti({ particleCount: 140, spread: 80, origin: { y: 0.6 } });
    setTimeout(function () { window.confetti({ particleCount: 90, spread: 120, origin: { y: 0.4 } }); }, 400);
  }

  document.addEventListener("alpine:init", function () {
    Alpine.data("liveHost", function () {
      return {
        s: {},
        busy: false,
        error: "",
        clock: 0,
        COLORS: LIVE_COLORS,
        fmtPoints: fmtPoints,
        init: function () {
          var self = this;
          this.stateUrl = this.$el.dataset.stateUrl;
          this.controlUrl = this.$el.dataset.controlUrl;
          this.autoRevealed = {};
          this.apply(readJson(this.$el) || {});
          this.poll();
          setInterval(function () {
            if (self.s.state === "question") self.clock = Math.floor(self.baseElapsed + (Date.now() - self.receivedAt) / 1000);
          }, 250);
          // Пульт/пернетақта: бос орын, →, Enter, PageDown — келесі қадам
          window.addEventListener("keydown", function (e) {
            var tag = e.target.tagName;
            if ((tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "BUTTON") && e.key !== "ArrowRight" && e.key !== "PageDown") return;
            if (e.key === " " || e.key === "ArrowRight" || e.key === "Enter" || e.key === "PageDown") {
              e.preventDefault();
              self.primary();
            }
          });
        },
        poll: function () {
          var self = this;
          fetch(this.stateUrl, { cache: "no-store", credentials: "same-origin" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) { if (d) { self.apply(d); self.error = ""; } })
            .catch(function () { self.error = "Байланыс үзілді, қайта қосылуда…"; })
            .finally(function () { setTimeout(function () { self.poll(); }, 1200); });
        },
        apply: function (d) {
          var finishedNow = d.state === "finished" && this.s.state && this.s.state !== "finished";
          this.s = d;
          this.baseElapsed = d.elapsed || 0;
          this.receivedAt = Date.now();
          if (d.state === "question") this.clock = Math.floor(this.baseElapsed);
          // Барлығы жауап берсе, жауап өзі ашылады
          var key = d.index;
          if (d.state === "question" && d.players > 0 && d.answered >= d.players && !this.autoRevealed[key]) {
            this.autoRevealed[key] = true;
            var self = this;
            setTimeout(function () { if (self.s.state === "question" && self.s.index === key) self.act("reveal"); }, 900);
          }
          if (finishedNow) burstConfetti();
        },
        act: function (action) {
          var self = this;
          if (this.busy) return;
          this.busy = true;
          livePost(this.controlUrl, { action: action, state: this.s.state, index: this.s.index })
            .then(function (d) {
              if (d.__status >= 400) { self.error = d.error || "Қате шықты. Қайта көріңіз."; return; }
              self.error = "";
              self.apply(d);
            })
            .catch(function () { self.error = "Байланыс үзілді. Қайта көріңіз."; })
            .finally(function () { self.busy = false; });
        },
        primary: function () {
          var next = { lobby: "start", question: "reveal", reveal: "next" }[this.s.state];
          if (next) this.act(next);
        },
        percent: function (i) {
          var counts = this.s.counts || [];
          var total = counts.reduce(function (a, b) { return a + b; }, 0);
          return total ? Math.round((100 * (counts[i] || 0)) / total) : 0;
        },
        levelText: function (level) { return LIVE_LEVELS[level] || ""; },
        fullscreen: function () {
          if (document.fullscreenElement) document.exitFullscreen();
          else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(function () {});
        },
      };
    });

    Alpine.data("livePlayer", function () {
      return {
        s: {},
        sending: false,
        error: "",
        offline: false,
        pending: null,
        COLORS: LIVE_COLORS,
        fmtPoints: fmtPoints,
        init: function () {
          var config = readJson(this.$el) || {};
          this.stateUrl = config.state_url;
          this.answerUrl = config.answer_url;
          this.apply(config.state || {});
          this.poll();
        },
        poll: function () {
          var self = this;
          if (this.s.state === "finished") return;
          // Сұрақ ашық тұрғанда жиірек, басқа кезде сирегірек
          var delay = this.s.state === "question" ? 1500 : 1800;
          setTimeout(function () {
            fetch(self.stateUrl, { cache: "no-store", credentials: "same-origin" })
              .then(function (r) { return r.ok ? r.json() : null; })
              .then(function (d) { self.offline = false; if (d) self.apply(d); })
              .catch(function () { self.offline = true; })
              .finally(function () { self.poll(); });
          }, delay);
        },
        apply: function (d) {
          var changed = d.state !== this.s.state || d.index !== this.s.index;
          var finishedNow = d.state === "finished" && this.s.state && this.s.state !== "finished";
          if (changed) { this.pending = null; this.error = ""; }
          this.s = d;
          if (finishedNow && d.rank && d.rank <= 3) burstConfetti();
          if (d.state === "reveal" && changed && d.result && d.result.correct && navigator.vibrate) navigator.vibrate(60);
        },
        myChoice: function () {
          return this.s.choice !== null && this.s.choice !== undefined ? this.s.choice : this.pending;
        },
        answered: function () {
          var c = this.myChoice();
          return c !== null && c !== undefined;
        },
        choose: function (i) {
          var self = this;
          if (this.s.state !== "question" || this.answered() || this.sending) return;
          this.sending = true;
          this.pending = i;
          var index = this.s.index;
          livePost(this.answerUrl, { q: index, choice: i })
            .then(function (d) {
              if (d.__status >= 400) {
                self.error = d.error || "Жауап жіберілмеді.";
                if (d.__status !== 409) self.pending = null;
                return;
              }
              if (self.s.index === index) self.s.choice = i;
            })
            .catch(function () { self.pending = null; self.error = "Байланыс үзілді. Қайта басыңыз."; })
            .finally(function () { self.sending = false; });
        },
      };
    });
  });

  /* ---------------------------------------------------------- Прогрессия және бөлшек (анимациялы визуалдар)
     sequenceViz: мүшелер бірінен соң бірі өсіп шығады; кіші бүтін сандарда әр бірлік нүкте болып «көбейеді».
     fractionViz: бүтіннің бөліктері (дөңгелек, 10×10 тор, жолақ) біртіндеп боялады. */
  var SVG_NS = "http://www.w3.org/2000/svg";
  var SUB_DIGITS = "₀₁₂₃₄₅₆₇₈₉";

  function svgEl(tag, attrs, parent) {
    var el = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(el);
    return el;
  }
  function subscript(n) {
    return String(n).split("").map(function (c) { return SUB_DIGITS[+c] || c; }).join("");
  }
  function reducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }
  function inPrint(el) {
    return !!el.closest(".print-sheet");
  }

  document.addEventListener("alpine:init", function () {
    Alpine.data("sequenceViz", function () {
      var cols = [];
      return {
        n: 1, count: 0, unit: "", kind: "arithmetic", first: 0, step: 0, symbol: "a",
        fmt: fmt,
        sub: subscript,
        init: function () {
          var self = this;
          var d = readJson(this.$el).data;
          this.kind = d.kind;
          this.first = d.first;
          this.step = d.step;
          this.count = d.count;
          this.unit = d.unit || "";
          this.symbol = d.kind === "geometric" ? "b" : "a";
          this.n = this.count;
          // SVG-де offsetWidth жоқ, сондықтан көрінуді биіктігі белгілі сыртқы div бойынша тексереміз
          whenVisible(this.$refs.stage, function () {
            self.draw();
            if (inPrint(self.$el) || reducedMotion()) self.showAll();
            else self.play();
          });
          this.$watch("n", function () { self.highlight(); });
          // Ені өзгерсе (терезе, проектор режимі) — анимациясыз қайта саламыз
          new ResizeObserver(function () {
            var w = self.$refs.stage.clientWidth;
            if (cols.length && self.drawnWidth && w && Math.abs(w - self.drawnWidth) > 2) {
              self.draw();
              self.showAll();
            }
          }).observe(this.$refs.stage);
        },
        term: function (k) {
          return this.kind === "geometric" ? this.first * Math.pow(this.step, k - 1) : this.first + (k - 1) * this.step;
        },
        sum: function (k) {
          var s = 0;
          for (var i = 1; i <= k; i++) s += this.term(i);
          return s;
        },
        label: function () {
          return this.kind === "geometric" ? "Геометриялық прогрессия · q = " + fmt(this.step) : "Арифметикалық прогрессия · d = " + fmt(this.step);
        },
        formula: function () {
          if (this.kind === "geometric") return "bₙ = b₁ · qⁿ⁻¹ = " + fmt(this.first) + " · " + fmt(this.step) + "ⁿ⁻¹";
          return "aₙ = a₁ + (n − 1)·d = " + fmt(this.first) + " + (n − 1)·" + fmt(this.step);
        },
        draw: function () {
          var svg = this.$refs.svg;
          var W = this.$refs.stage.clientWidth || 600, H = this.$refs.stage.clientHeight || 300;
          this.drawnWidth = W;
          svg.setAttribute("viewBox", "0 0 " + W + " " + H);
          svg.textContent = "";
          cols = [];
          var terms = [];
          for (var k = 1; k <= this.count; k++) terms.push(this.term(k));
          var top = 34, bottom = 30, plotH = H - top - bottom;
          var cw = W / this.count;
          var maxV = Math.max.apply(null, terms.concat([0])), minV = Math.min.apply(null, terms.concat([0]));
          var span = maxV - minV || 1;
          var baseY = top + plotH * (maxV / span);
          var items = terms.every(function (t) { return t >= 0 && t <= 64 && Math.abs(t - Math.round(t)) < 1e-9; }) && maxV > 0;
          // Нүктелер режимі: ең үлкен мүше бағанға сыятындай нүкте өлшемі
          var r = 0, perRow = 1;
          if (items) {
            for (r = 16; r >= 2.5; r -= 0.5) {
              perRow = Math.max(1, Math.floor((cw - 10) / (2 * r + 3)));
              if (Math.ceil(maxV / perRow) * (2 * r + 3) <= plotH) break;
            }
          }
          svgEl("line", { x1: 0, y1: baseY, x2: W, y2: baseY, stroke: "#cbd5e1", "stroke-width": 1.5 }, svg);
          for (var i = 0; i < this.count; i++) {
            var v = terms[i], cx = cw * i + cw / 2;
            var g = svgEl("g", { class: "seq-col" }, svg);
            if (items) {
              var gap = 2 * r + 3, rowW = Math.min(perRow, Math.max(1, v)) * gap;
              for (var j = 0; j < Math.round(v); j++) {
                var row = Math.floor(j / perRow), colIdx = j % perRow;
                var dot = svgEl("circle", {
                  cx: cx - rowW / 2 + gap / 2 + colIdx * gap, cy: baseY - gap / 2 - row * gap, r: r,
                  class: "seq-dot", fill: i % 2 ? "#8b5cf6" : "#6366f1",
                }, g);
                dot.style.transitionDelay = Math.min(j * 22, 700) + "ms";
              }
            } else {
              var h = Math.abs(v) / span * plotH;
              svgEl("rect", {
                x: cx - Math.min(cw * 0.32, 34), y: v >= 0 ? baseY - h : baseY, width: Math.min(cw * 0.64, 68), height: Math.max(h, 1),
                rx: 6, class: "seq-bar", fill: i % 2 ? "#8b5cf6" : "#6366f1",
              }, g);
            }
            var valueY = v >= 0 ? baseY - (items ? Math.ceil(Math.max(v, 1) / perRow) * (2 * r + 3) : Math.abs(v) / span * plotH) - 8 : baseY + Math.abs(v) / span * plotH + 16;
            var valueText = svgEl("text", { x: cx, y: Math.max(14, valueY), "text-anchor": "middle", class: "seq-value" }, g);
            valueText.textContent = fmt(v);
            var name = svgEl("text", { x: cx, y: H - 8, "text-anchor": "middle", class: "seq-name" }, svg);
            name.textContent = this.symbol + subscript(i + 1);
            if (i > 0) {
              var badge = svgEl("text", { x: cw * i, y: top - 14, "text-anchor": "middle", class: "seq-step" }, g);
              badge.textContent = this.kind === "geometric" ? "×" + fmt(this.step) : (this.step >= 0 ? "+" : "−") + fmt(Math.abs(this.step));
            }
            cols.push(g);
          }
          this.highlight();
        },
        highlight: function () {
          var n = this.n;
          cols.forEach(function (g, i) {
            g.classList.toggle("seq-dim", i >= n);
            g.classList.toggle("seq-current", i === n - 1);
          });
        },
        showAll: function () {
          cols.forEach(function (g) { g.classList.add("seq-on"); });
        },
        play: function () {
          var self = this;
          clearTimeout(this.timer);
          this.n = this.count;
          cols.forEach(function (g) { g.classList.remove("seq-on"); });
          var i = 0;
          var next = function () {
            if (i >= cols.length) return;
            cols[i].classList.add("seq-on");
            i += 1;
            self.timer = setTimeout(next, 650);
          };
          this.timer = setTimeout(next, 250);
        },
      };
    });

    Alpine.data("fractionViz", function () {
      var cells = [];
      return {
        part: 0, whole: 1, style: "pie", label: "",
        init: function () {
          var self = this;
          var d = readJson(this.$el).data;
          this.part = d.part;
          this.whole = d.whole;
          this.style = d.style;
          this.label = d.label || "";
          // Сызба viewBox бойынша масштабталады: өлшемді күтпей салып, анимацияны көрінгенде бастаймыз
          // (SVG-де offsetWidth жоқ, сондықтан whenVisible сыртқы div-ке қойылады)
          this.draw();
          whenVisible(this.$el, function () {
            if (inPrint(self.$el) || reducedMotion()) self.fillAll();
            else self.play();
          });
        },
        percentText: function () {
          return fmt(Math.round((1000 * this.part) / this.whole) / 10) + "%";
        },
        draw: function () {
          var svg = this.$refs.svg;
          svg.textContent = "";
          cells = [];
          var n = this.whole, i;
          if (this.style === "pie") {
            svg.setAttribute("viewBox", "0 0 240 240");
            var cx = 120, cy = 120, R = 108;
            for (i = 0; i < n; i++) {
              var a0 = -Math.PI / 2 + (2 * Math.PI * i) / n, a1 = -Math.PI / 2 + (2 * Math.PI * (i + 1)) / n;
              var large = a1 - a0 > Math.PI ? 1 : 0;
              var d = "M" + cx + " " + cy + " L" + (cx + R * Math.cos(a0)) + " " + (cy + R * Math.sin(a0)) +
                " A" + R + " " + R + " 0 " + large + " 1 " + (cx + R * Math.cos(a1)) + " " + (cy + R * Math.sin(a1)) + " Z";
              cells.push(svgEl("path", { d: d, class: "frac-cell", stroke: "#fff", "stroke-width": n > 40 ? 0.5 : 2 }, svg));
            }
          } else if (this.style === "grid") {
            var colsN = n === 100 ? 10 : Math.ceil(Math.sqrt(n));
            var rowsN = Math.ceil(n / colsN), size = 22, gap = 3;
            svg.setAttribute("viewBox", "0 0 " + (colsN * (size + gap) + gap) + " " + (rowsN * (size + gap) + gap));
            for (i = 0; i < n; i++) {
              cells.push(svgEl("rect", { x: gap + (i % colsN) * (size + gap), y: gap + Math.floor(i / colsN) * (size + gap), width: size, height: size, rx: 4, class: "frac-cell" }, svg));
            }
          } else {
            svg.setAttribute("viewBox", "0 0 320 70");
            var w = 312 / n;
            for (i = 0; i < n; i++) {
              cells.push(svgEl("rect", { x: 4 + i * w, y: 10, width: Math.max(w - 2, 1), height: 50, rx: n > 30 ? 1 : 6, class: "frac-cell" }, svg));
            }
          }
        },
        fillAll: function () {
          var part = this.part;
          cells.forEach(function (c, i) { c.classList.toggle("frac-on", i < part); });
        },
        play: function () {
          var self = this;
          clearTimeout(this.timer);
          cells.forEach(function (c) { c.classList.remove("frac-on"); });
          var i = 0, delay = Math.max(15, Math.min(160, 1600 / Math.max(this.part, 1)));
          var next = function () {
            if (i >= self.part || i >= cells.length) return;
            cells[i].classList.add("frac-on");
            i += 1;
            self.timer = setTimeout(next, delay);
          };
          this.timer = setTimeout(next, 250);
        },
      };
    });
  });
})();
