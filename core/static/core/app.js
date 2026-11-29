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
    };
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
          } else {
            this.kind = "see";
            d = d || {};
            d.life_examples = d.life_examples || [];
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
          this.fnText = (this.data.visual.data.functions || []).join("\n");
          this.visualText = JSON.stringify(this.data.visual.data, null, 2);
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
      };
    });

    /* ---------------------------------------------------------- Функция графигі (жүгірткімен) */
    Alpine.data("functionGraph", function () {
      var board = null;
      var fns = [];
      return {
        x: 0, min: 0, max: 1, step: 1, xUnit: "", yUnit: "", ready: false,
        fmt: fmt,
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
          var b = makeBoard(this.$refs.board, [xr[0] - px, yr[1] + py, xr[1] + px, yr[0] - py], {
            axis: true,
            defaultAxes: {
              x: { name: d.x_label || "x", withLabel: true, label: { position: "rt", offset: [-8, 14], anchorX: "right" }, strokeColor: COLORS.slate, ticks: { strokeColor: COLORS.grid, label: { fontSize: 12, strokeColor: COLORS.slate } } },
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

          (data.segments || []).forEach(function (s) {
            var A = P[s.a], B = P[s.b];
            if (!A || !B) return;
            board.create("segment", [A, B], { strokeColor: COLORS.violetDark, strokeWidth: 3, highlight: false, fixed: true });
            var original = dist(A, B);
            var unit = (s.label || "").replace(/^[\s\d.,]+/, "").trim();
            var offset = size * 0.07;
            var pos = function () {
              var mx = (A.X() + B.X()) / 2, my = (A.Y() + B.Y()) / 2;
              var nx = -(B.Y() - A.Y()), ny = B.X() - A.X();
              var len = Math.hypot(nx, ny) || 1;
              nx /= len; ny /= len;
              if ((mx - cx) * nx + (my - cy) * ny < 0) { nx = -nx; ny = -ny; }
              return [mx + nx * offset, my + ny * offset];
            };
            board.create("text", [
              function () { return pos()[0]; },
              function () { return pos()[1]; },
              function () {
                var L = dist(A, B);
                if (Math.abs(L - original) < 1e-9 && s.label) return s.label;
                return fmt(L) + (unit ? " " + unit : "");
              },
            ], { anchorX: "middle", anchorY: "middle", fontSize: 15, strokeColor: COLORS.ink, fixed: true, highlight: false });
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
          (data.labels || []).forEach(function (l) {
            board.create("text", [l.x, l.y, l.text], { fontSize: 15, strokeColor: COLORS.ink, fixed: true, highlight: false });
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
})();
