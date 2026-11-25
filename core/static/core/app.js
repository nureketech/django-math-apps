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
})();
