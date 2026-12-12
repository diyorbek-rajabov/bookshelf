/*
 * Live cover + spine preview on the Book change form.
 * Mirrors the server logic in apps/books/services/images.py and models.py:
 *  - spine colour = manual value, else the cover's dominant colour
 *  - text colour  = manual value, else ink/white by WCAG contrast
 *  - spine width  = page count mapped onto 28–56 px
 */
(function () {
  "use strict";

  var HEX = /^#[0-9a-f]{6}$/i;
  var INK = "#1C1B19";
  var WHITE = "#FFFFFF";
  var FALLBACK = "#8A8378";

  function luminance(hex) {
    var v = hex.replace("#", "");
    var rgb = [0, 2, 4].map(function (i) {
      var c = parseInt(v.substr(i, 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
  }

  function contrast(a, b) {
    var la = luminance(a), lb = luminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  }

  function pickText(bg) {
    return contrast(bg, WHITE) >= contrast(bg, INK) ? WHITE : INK;
  }

  function toHex(r, g, b) {
    return "#" + [r, g, b].map(function (c) {
      return ("0" + Math.round(c).toString(16)).slice(-2);
    }).join("").toUpperCase();
  }

  /* Approximate the server's palette scoring with 4-bit colour buckets. */
  function dominantColor(img) {
    var size = 64;
    var canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    var ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, size, size);
    ctx.drawImage(img, 0, 0, size, size);
    var data = ctx.getImageData(0, 0, size, size).data;
    var buckets = {};
    for (var i = 0; i < data.length; i += 4) {
      var key = (data[i] >> 4) + "," + (data[i + 1] >> 4) + "," + (data[i + 2] >> 4);
      var b = buckets[key] || (buckets[key] = { n: 0, r: 0, g: 0, b: 0 });
      b.n += 1; b.r += data[i]; b.g += data[i + 1]; b.b += data[i + 2];
    }
    var best = null, bestScore = -1;
    Object.keys(buckets).forEach(function (k) {
      var b = buckets[k];
      var r = b.r / b.n / 255, g = b.g / b.n / 255, bl = b.b / b.n / 255;
      var max = Math.max(r, g, bl), min = Math.min(r, g, bl);
      var l = (max + min) / 2;
      var s = max === min ? 0 : (l > 0.5 ? (max - min) / (2 - max - min) : (max - min) / (max + min));
      var extremity = (l > 0.94 || l < 0.05) ? 0.35 : 1;
      var score = b.n * (0.6 + s) * extremity;
      if (score > bestScore) { bestScore = score; best = b; }
    });
    return best ? toHex(best.r / best.n, best.g / best.n, best.b / best.n) : FALLBACK;
  }

  function spineWidth(pages) {
    var p = parseInt(pages, 10);
    if (!p || p < 1) return 38;
    p = Math.min(Math.max(p, 80), 900);
    return Math.round(28 + (p - 80) / (900 - 80) * (56 - 28));
  }

  function initials(author) {
    var parts = (author || "").replace(/\./g, " ").split(/\s+/).filter(function (p) {
      return /\p{L}/u.test(p.charAt(0));
    });
    if (!parts.length) return "";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0].charAt(0) + parts[parts.length - 1].charAt(0)).toUpperCase();
  }

  /* Adds a native colour picker and an "auto" reset next to each hex field. */
  function enhanceColorInput(input, onChange) {
    var picker = document.createElement("input");
    picker.type = "color";
    picker.className = "bookshelf-color-picker";
    picker.setAttribute("aria-label", input.name.replace(/_/g, " ") + " picker");
    var reset = document.createElement("button");
    reset.type = "button";
    reset.className = "bookshelf-color-reset";
    reset.textContent = "auto";
    input.insertAdjacentElement("afterend", reset);
    input.insertAdjacentElement("afterend", picker);

    function sync() {
      var valid = HEX.test(input.value.trim());
      input.classList.toggle("is-invalid", input.value.trim() !== "" && !valid);
      if (valid) picker.value = input.value.trim().toLowerCase();
      picker.classList.toggle("is-auto", !valid);
      onChange();
    }
    picker.addEventListener("input", function () {
      input.value = picker.value.toUpperCase();
      sync();
    });
    input.addEventListener("input", sync);
    reset.addEventListener("click", function () {
      input.value = "";
      sync();
    });
    sync();
  }

  function init() {
    var root = document.querySelector(".bookshelf-preview");
    if (!root) return;
    var spine = root.querySelector(".bookshelf-preview__spine");
    var spineTitle = root.querySelector(".bookshelf-preview__title");
    var spineInitials = root.querySelector(".bookshelf-preview__initials");
    var img = root.querySelector(".bookshelf-preview__cover img");
    var empty = root.querySelector(".bookshelf-preview__empty");
    var swatch = root.querySelector(".bookshelf-preview__swatch");
    var label = root.querySelector(".bookshelf-preview__label");

    var coverInput = document.getElementById("id_cover");
    var spineInput = document.getElementById("id_spine_color");
    var textInput = document.getElementById("id_spine_text_color");
    var titleInput = document.getElementById("id_title_uz");
    var authorInput = document.getElementById("id_author");
    var pagesInput = document.getElementById("id_pages");

    function render() {
      var coverColor = root.dataset.coverColor || "";
      var manualBg = spineInput && HEX.test(spineInput.value.trim()) ? spineInput.value.trim().toUpperCase() : "";
      var bg = manualBg || coverColor || FALLBACK;
      var manualFg = textInput && HEX.test(textInput.value.trim()) ? textInput.value.trim().toUpperCase() : "";
      var fg = manualFg || pickText(bg);
      spine.style.backgroundColor = bg;
      spine.style.color = fg;
      spine.style.width = spineWidth(pagesInput && pagesInput.value) + "px";
      if (titleInput && titleInput.value) spineTitle.textContent = titleInput.value;
      if (authorInput) spineInitials.textContent = initials(authorInput.value);
      swatch.style.backgroundColor = bg;
      label.textContent = bg + (manualBg ? " · manual" : " · auto") + " / text " + fg +
        " · contrast " + contrast(bg, fg).toFixed(1) + ":1";
    }

    if (coverInput) {
      coverInput.addEventListener("change", function () {
        var file = coverInput.files && coverInput.files[0];
        if (!file) return;
        var url = URL.createObjectURL(file);
        var probe = new Image();
        probe.onload = function () {
          root.dataset.coverColor = dominantColor(probe);
          img.src = url;
          img.hidden = false;
          empty.hidden = true;
          render();
        };
        probe.onerror = function () {
          URL.revokeObjectURL(url);
          label.textContent = "This file cannot be read as an image.";
        };
        probe.src = url;
      });
    }

    [titleInput, authorInput, pagesInput].forEach(function (el) {
      if (el) el.addEventListener("input", render);
    });
    if (spineInput) enhanceColorInput(spineInput, render);
    if (textInput) enhanceColorInput(textInput, render);
    render();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
