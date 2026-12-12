/**
 * Infinite 3D bookshelf.
 *
 * Every book is a small CSS box (spine, front cover, back cover). Spines face
 * the viewer; the centred book turns ~78° and slides forward to show its
 * cover. Only the books that can be on screen (±`slots` around the centre)
 * exist in the DOM: nodes leaving the window are recycled for the books
 * entering it, so the DOM stays bounded however long the shelf is.
 *
 * Positions are recomputed from cached geometry on every move and written as
 * transforms only, so moving never reads layout. Geometry is re-read on
 * resize (ResizeObserver) and nowhere else.
 */

const LOOP_MIN_BOOKS = 5; // fewer than this: no looping, the shelf just ends
const IMAGE_RADIUS = 3; // covers are loaded for books this close to the centre
const MAX_SLOTS = 36;
const DRAG_THRESHOLD = 6;
const WHEEL_STEP = 40;
const WHEEL_COOLDOWN = 70;
const CENTER_TILT = -78;

const mod = (n, m) => ((n % m) + m) % m;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** Stable height factor (0.86–1.00) per book, so the row looks like real books. */
export function heightFactor(slug = "") {
  let h = 2166136261;
  for (let i = 0; i < slug.length; i++) h = Math.imul(h ^ slug.charCodeAt(i), 16777619);
  return 0.86 + ((h >>> 0) % 15) / 100;
}

export function format(template, values) {
  return template.replace(/%\((\w+)\)s/g, (_, key) => (values[key] ?? "").toString());
}

export class Shelf {
  /**
   * @param {HTMLElement} root  element with [data-stage] and [data-track]
   * @param {object} options
   * @param {(book: object, index: number, total: number) => void} [options.onChange]
   * @param {(book: object) => string} [options.hrefFor]
   * @param {(book: object) => string} [options.labelFor]
   */
  constructor(root, { onChange = () => {}, hrefFor = (b) => b.url, labelFor = (b) => b.title } = {}) {
    this.root = root;
    this.stage = root.querySelector("[data-stage]");
    this.track = root.querySelector("[data-track]");
    this.onChange = onChange;
    this.hrefFor = hrefFor;
    this.labelFor = labelFor;

    this.books = [];
    this.loop = false;
    this.center = 0;
    this.nodes = new Map(); // logical index -> element
    this.pool = [];
    this.reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    this._drag = null;
    this._suppressClick = false;
    this._wheel = { acc: 0, last: 0, timer: 0 };

    this._measure();
    this._bind();
  }

  // -- public API ---------------------------------------------------------
  get size() {
    return this.books.length;
  }

  get currentBook() {
    return this.size ? this.books[mod(this.center, this.size)] : null;
  }

  get currentIndex() {
    return this.size ? mod(this.center, this.size) : -1;
  }

  /** Replace the books on the shelf (no animation; the caller animates the swap). */
  setBooks(books, startSlug = "") {
    for (const el of this.nodes.values()) this._release(el);
    this.nodes.clear();
    this.books = books.slice();
    this.loop = this.books.length >= LOOP_MIN_BOOKS;
    const start = this.books.findIndex((b) => b.slug === startSlug);
    this.center = start >= 0 ? start : 0;
    this._render(true);
    this._emit();
  }

  move(delta) {
    if (!this.size || !delta) return;
    const next = this.loop ? this.center + delta : clamp(this.center + delta, 0, this.size - 1);
    if (next === this.center) return;
    this.center = next;
    this._render(false);
    this._emit();
  }

  /** Bring the book at list position `index` to the centre by the shortest way. */
  goToIndex(index) {
    if (!this.size) return;
    const current = mod(this.center, this.size);
    let delta = index - current;
    if (this.loop) {
      if (delta > this.size / 2) delta -= this.size;
      if (delta < -this.size / 2) delta += this.size;
    }
    this.move(delta);
  }

  canMove(direction) {
    if (!this.size) return false;
    if (this.loop) return this.size > 1;
    return direction < 0 ? this.center > 0 : this.center < this.size - 1;
  }

  openCurrent() {
    const book = this.currentBook;
    if (book) window.location.assign(this.hrefFor(book));
  }

  // -- geometry -------------------------------------------------------------
  _measure() {
    const css = getComputedStyle(this.root);
    const num = (name, fallback) => parseFloat(css.getPropertyValue(name)) || fallback;
    // --book-h may be a clamp() of viewport units: read the resolved height.
    this.bookH = parseFloat(getComputedStyle(this.track).height) || num("--book-h", 300);
    this.coverW = Math.round(this.bookH * num("--cover-ratio", 0.666));
    this.gap = num("--shelf-gap", 6);
    this.centerGap = num("--center-gap", 34);
    this.scale = clamp(this.bookH / 300, 0.68, 1.2);
    const swap = this.track.parentElement;
    this.perspective = parseFloat(getComputedStyle(swap).perspective) || 1500;
    // perspective-origin y as a fraction of the book height (CSS: 42%)
    this.originY = 0.42;
    this.stageW = this.stage.clientWidth || window.innerWidth;
    const minStep = 28 * this.scale + this.gap;
    this.slots = Math.min(MAX_SLOTS, Math.ceil((this.stageW / 2 - this.coverW / 2) / minStep) + 2);
    this.track.style.setProperty("--c", `${this.coverW}px`);
  }

  _thickness(book) {
    return Math.round((book.spine?.width || 38) * this.scale);
  }

  // -- rendering ------------------------------------------------------------
  _render(instant) {
    const n = this.size;
    if (!n) return;
    const keep = new Set();
    const fresh = [];
    const reduced = this.reducedMotion.matches;
    const lift = Math.round(this.bookH * 0.12);

    const place = (logical, offset, x) => {
      keep.add(logical);
      let el = this.nodes.get(logical);
      if (!el) {
        el = this._acquire(logical);
        fresh.push(el);
      } else if (instant) {
        fresh.push(el);
      }
      const t = this._thickness(this.books[mod(logical, n)]);
      let y = 0;
      let z = 0;
      let rotate = 0;
      if (offset === 0) {
        rotate = reduced ? -90 : CENTER_TILT;
        // keep the turned cover in front of the row of spines
        z = this.coverW / 2 - (t / 2) * Math.abs(Math.sin((rotate * Math.PI) / 180)) + (reduced ? 0 : lift);
        // Coming closer makes the book look bigger. Shift it so its bottom
        // edge projects onto the same line as the spines' bottoms (the plank):
        // H(1-o)·fSpine = (H(1-o) + y)·fCover
        const P = this.perspective;
        const fSpine = P / (P - this.coverW / 2);
        const fCover = P / (P - (z + (t / 2) * 0.98));
        y = this.bookH * (1 - this.originY) * (fSpine / fCover - 1);
      }
      el.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,${z.toFixed(1)}px) rotateY(${rotate}deg)`;
      this._setCenterState(el, offset === 0);
      this._maybeLoadImage(el, Math.abs(offset));
    };

    place(this.center, 0, 0);
    // right side
    let cursor = this.coverW / 2 + this.centerGap;
    for (let o = 1; o <= this.slots; o++) {
      const logical = this.center + o;
      if (!this.loop && logical >= n) break;
      const t = this._thickness(this.books[mod(logical, n)]);
      place(logical, o, cursor + t / 2);
      cursor += t + this.gap;
    }
    // left side
    cursor = -(this.coverW / 2 + this.centerGap);
    for (let o = 1; o <= this.slots; o++) {
      const logical = this.center - o;
      if (!this.loop && logical < 0) break;
      const t = this._thickness(this.books[mod(logical, n)]);
      place(logical, -o, cursor - t / 2);
      cursor -= t + this.gap;
    }

    for (const [logical, el] of this.nodes) {
      if (!keep.has(logical)) {
        this.nodes.delete(logical);
        this._release(el);
      }
    }

    if (fresh.length) {
      // New nodes appear at their final position; re-enable transitions after
      // the browser has painted that position once.
      for (const el of fresh) el.classList.add("no-anim");
      requestAnimationFrame(() =>
        requestAnimationFrame(() => {
          for (const el of fresh) el.classList.remove("no-anim");
        }),
      );
    }
  }

  _acquire(logical) {
    const book = this.books[mod(logical, this.size)];
    const el = this.pool.pop() || this._createNode();
    el.dataset.index = String(mod(logical, this.size));
    el.href = this.hrefFor(book);
    el.style.setProperty("--t", `${this._thickness(book)}px`);
    el.style.setProperty("--hf", heightFactor(book.slug).toFixed(2));
    el.style.setProperty("--bg", book.spine?.color || "#8A8378");
    el.style.setProperty("--fg", book.spine?.text_color || "#FFFFFF");
    el._title.textContent = book.title;
    el._initials.textContent = book.initials || "";
    const img = el._img;
    img.classList.remove("is-loaded");
    img.removeAttribute("src");
    img.alt = book.title;
    img.dataset.src = book.cover_thumb || book.cover || "";
    el._label = this.labelFor(book);
    el.classList.remove("is-center");
    el.removeAttribute("tabindex"); // forces _setCenterState to apply a fresh a11y state
    this.track.appendChild(el);
    this.nodes.set(logical, el);
    return el;
  }

  _release(el) {
    el.remove();
    if (this.pool.length < MAX_SLOTS * 2 + 1) this.pool.push(el);
  }

  _createNode() {
    const el = document.createElement("a");
    el.className = "book";
    el.draggable = false;
    el.innerHTML =
      '<span class="book__body">' +
      '<span class="book__face book__spine"><span class="book__spine-title"></span>' +
      '<span class="book__spine-initials"></span></span>' +
      '<span class="book__face book__cover"><img decoding="async" draggable="false" alt=""></span>' +
      '<span class="book__face book__back"></span>' +
      '<span class="book__shadow"></span>' +
      "</span>";
    el._title = el.querySelector(".book__spine-title");
    el._initials = el.querySelector(".book__spine-initials");
    el._img = el.querySelector("img");
    el._img.addEventListener("load", () => el._img.classList.add("is-loaded"));
    return el;
  }

  _setCenterState(el, isCenter) {
    if (el.classList.contains("is-center") === isCenter && el.hasAttribute("tabindex")) return;
    el.classList.toggle("is-center", isCenter);
    el.tabIndex = isCenter ? 0 : -1;
    if (isCenter) {
      el.removeAttribute("aria-hidden");
      el.setAttribute("aria-label", el._label);
    } else {
      el.setAttribute("aria-hidden", "true");
      el.removeAttribute("aria-label");
    }
  }

  _maybeLoadImage(el, distance) {
    const img = el._img;
    if (distance > IMAGE_RADIUS || !img.dataset.src || img.getAttribute("src")) return;
    img.src = img.dataset.src;
  }

  _emit() {
    const book = this.currentBook;
    if (book) this.onChange(book, this.currentIndex, this.size);
  }

  // -- input ----------------------------------------------------------------
  _bind() {
    this.track.addEventListener("click", (e) => this._onClick(e));
    this.stage.addEventListener("wheel", (e) => this._onWheel(e), { passive: false });
    this.stage.addEventListener("pointerdown", (e) => this._onPointerDown(e));
    this.stage.addEventListener("pointermove", (e) => this._onPointerMove(e));
    this.stage.addEventListener("pointerup", (e) => this._onPointerUp(e));
    this.stage.addEventListener("pointercancel", (e) => this._onPointerUp(e));
    this.stage.addEventListener("dragstart", (e) => e.preventDefault());

    let frame = 0;
    const remeasure = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const before = `${this.bookH}|${this.stageW}`;
        this._measure();
        if (`${this.bookH}|${this.stageW}` !== before) this._render(true);
      });
    };
    if ("ResizeObserver" in window) new ResizeObserver(remeasure).observe(this.stage);
    else window.addEventListener("resize", remeasure);
    this.reducedMotion.addEventListener?.("change", () => this._render(true));
  }

  _onClick(e) {
    const el = e.target.closest(".book");
    if (!el) return;
    if (this._suppressClick) {
      e.preventDefault();
      return;
    }
    if (el.classList.contains("is-center")) return; // follow the link
    e.preventDefault();
    this.goToIndex(Number(el.dataset.index));
  }

  _onWheel(e) {
    if (e.ctrlKey || !this.size) return;
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? this.stageW : 1;
    const delta = (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) * unit;
    if (!delta) return;
    e.preventDefault();
    const w = this._wheel;
    w.acc += delta;
    clearTimeout(w.timer);
    w.timer = setTimeout(() => (w.acc = 0), 180);
    const now = performance.now();
    if (Math.abs(w.acc) >= WHEEL_STEP && now - w.last >= WHEEL_COOLDOWN) {
      this.move(Math.sign(w.acc));
      w.acc = 0;
      w.last = now;
    }
  }

  _onPointerDown(e) {
    if (e.button !== 0 || !this.size) return;
    this._drag = {
      id: e.pointerId,
      startX: e.clientX,
      lastX: e.clientX,
      lastT: e.timeStamp,
      velocity: 0,
      offset: 0,
      active: false,
    };
    this._suppressClick = false;
  }

  _onPointerMove(e) {
    const d = this._drag;
    if (!d || e.pointerId !== d.id) return;
    const dx = e.clientX - d.lastX;
    const dt = Math.max(1, e.timeStamp - d.lastT);
    d.velocity = d.velocity * 0.6 + (dx / dt) * 0.4;
    d.lastX = e.clientX;
    d.lastT = e.timeStamp;

    if (!d.active) {
      if (Math.abs(e.clientX - d.startX) < DRAG_THRESHOLD) return;
      d.active = true;
      this._suppressClick = true;
      this.stage.setPointerCapture?.(e.pointerId);
      this.stage.classList.add("is-dragging");
      this.track.classList.remove("is-settling");
    }

    const step = (38 * this.scale + this.gap) * 1.5;
    d.offset += dx;
    while (d.offset > step) {
      d.offset -= step;
      this.move(-1);
    }
    while (d.offset < -step) {
      d.offset += step;
      this.move(1);
    }
    if (!this.canMove(d.offset > 0 ? -1 : 1)) d.offset *= 0.5; // resist at the ends
    this.track.style.transform = `translate3d(${(d.offset * 0.6).toFixed(1)}px,0,0)`;
  }

  _onPointerUp(e) {
    const d = this._drag;
    if (!d || e.pointerId !== d.id) return;
    this._drag = null;
    if (!d.active) return;
    this.stage.classList.remove("is-dragging");
    this.stage.releasePointerCapture?.(e.pointerId);
    if (Math.abs(d.velocity) > 0.45) {
      this.move(-clamp(Math.round(d.velocity * 4), -6, 6));
    }
    this.track.classList.add("is-settling");
    this.track.style.transform = "";
    // the click that follows this pointerup must not open/select a book
    setTimeout(() => (this._suppressClick = false), 0);
  }
}
