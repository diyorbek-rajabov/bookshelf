/**
 * Home page: loads books + genres from the API, builds the tabs and drives
 * the shelf, caption, live announcements and URL state.
 */
import { Shelf, format } from "./shelf.js";
import { renderTabs } from "./tabs.js";

const SWAP_MS = 225; // half of the ~450 ms tab transition
const FETCH_TIMEOUT_MS = 10000;

const root = document.querySelector("[data-shelf]");
if (root) init(root);

async function fetchJSON(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const response = await fetch(url, {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function init(root) {
  const strings = JSON.parse(document.getElementById("shelf-strings").textContent);
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const $ = (selector) => root.querySelector(selector);
  const tabsEl = document.querySelector("[data-tabs]");
  const swap = $("[data-swap]");
  const skeleton = $("[data-skeleton]");
  const message = $("[data-message]");
  const messageText = $("[data-message-text]");
  const retry = $("[data-retry]");
  const caption = $("[data-caption]");
  const captionTitle = $("[data-caption-title]");
  const captionMeta = $("[data-caption-meta]");
  const live = $("[data-live]");
  const prev = $("[data-prev]");
  const next = $("[data-next]");

  let allBooks = [];
  let genre = root.dataset.initialGenre || "";
  let swapToken = 0;
  let announceTimer = 0;
  let urlTimer = 0;

  const hrefFor = (book) => (genre ? `${book.url}?tab=${encodeURIComponent(genre)}` : book.url);

  const shelf = new Shelf(root, {
    hrefFor,
    labelFor: (book) => format(strings.openBook, { title: book.title, author: book.author }),
    onChange: (book, index, total) => {
      captionTitle.textContent = book.title;
      captionMeta.textContent = [book.author, book.year_published].filter(Boolean).join(" · ");
      if (!reducedMotion.matches && caption.animate) {
        caption.animate(
          [
            { opacity: 0, transform: "translate3d(0, 6px, 0)" },
            { opacity: 1, transform: "none" },
          ],
          { duration: 320, easing: "cubic-bezier(0.22, 0.75, 0.2, 1)" },
        );
      }
      prev.disabled = !shelf.canMove(-1);
      next.disabled = !shelf.canMove(1);

      clearTimeout(announceTimer);
      announceTimer = setTimeout(() => {
        live.textContent = format(strings.announce, {
          index: index + 1,
          total,
          title: book.title,
          author: book.author,
        });
      }, 350);

      clearTimeout(urlTimer);
      urlTimer = setTimeout(() => syncUrl(book), 250);
    },
  });

  function syncUrl(book) {
    const url = new URL(window.location.href);
    if (genre) url.searchParams.set("genre", genre);
    else url.searchParams.delete("genre");
    if (book) url.searchParams.set("book", book.slug);
    else url.searchParams.delete("book");
    history.replaceState(history.state, "", url);
  }

  function showMessage(text, { canRetry = false } = {}) {
    messageText.textContent = text;
    retry.hidden = !canRetry;
    message.hidden = false;
  }

  function hideMessage() {
    message.hidden = true;
  }

  function booksFor(slug) {
    return slug ? allBooks.filter((b) => b.genre.slug === slug) : allBooks;
  }

  function fill(list, startSlug) {
    shelf.setBooks(list, startSlug);
    const empty = list.length === 0;
    if (empty) {
      showMessage(strings.empty);
      captionTitle.innerHTML = "&nbsp;";
      captionMeta.innerHTML = "&nbsp;";
      live.textContent = strings.empty;
      prev.disabled = next.disabled = true;
      syncUrl(null);
    } else {
      hideMessage();
    }
  }

  async function switchGenre(slug) {
    genre = slug;
    const token = ++swapToken;
    const list = booksFor(slug);
    if (reducedMotion.matches) {
      fill(list, "");
      return;
    }
    swap.classList.add("is-leaving");
    await wait(SWAP_MS);
    if (token !== swapToken) return;
    fill(list, "");
    swap.classList.remove("is-leaving");
    swap.classList.add("is-entering");
    await nextFrame();
    if (token !== swapToken) return;
    swap.classList.remove("is-entering");
  }

  async function load() {
    hideMessage();
    skeleton.hidden = false;
    root.setAttribute("aria-busy", "true");
    live.textContent = strings.loading;
    try {
      const [books, genres] = await Promise.all([
        fetchJSON(root.dataset.apiBooks),
        fetchJSON(root.dataset.apiGenres),
      ]);
      allBooks = books;
      if (!genres.some((g) => g.slug === genre)) genre = "";

      if (genres.length) {
        renderTabs(tabsEl, {
          items: [
            { slug: "", name: strings.all, count: allBooks.length },
            ...genres.map((g) => ({ slug: g.slug, name: g.name, count: g.book_count })),
          ],
          active: genre,
          panelId: root.id,
          onSelect: switchGenre,
        });
      }
      skeleton.hidden = true;
      fill(booksFor(genre), root.dataset.initialBook || "");
    } catch (error) {
      console.error("Bookshelf: could not load books", error);
      skeleton.hidden = true;
      showMessage(strings.error, { canRetry: true });
      live.textContent = strings.error;
    } finally {
      root.removeAttribute("aria-busy");
    }
  }

  // -- controls -------------------------------------------------------------
  prev.addEventListener("click", () => shelf.move(-1));
  next.addEventListener("click", () => shelf.move(1));
  retry.addEventListener("click", load);

  root.addEventListener("keydown", (e) => {
    if (e.target !== root) return;
    if (e.key === "Enter") {
      e.preventDefault();
      shelf.openCurrent();
    } else if (e.key === "Home") {
      e.preventDefault();
      shelf.goToIndex(0);
    } else if (e.key === "End") {
      e.preventDefault();
      shelf.goToIndex(shelf.size - 1);
    }
  });

  // ← → browse the shelf from anywhere on the page, except inside the tabs
  // (they use arrows themselves) or while typing.
  document.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const target = e.target;
    if (target.closest?.('[role="tablist"], input, textarea, select, [contenteditable="true"]')) return;
    e.preventDefault();
    const wasOnBook = target.classList?.contains("book");
    shelf.move(e.key === "ArrowLeft" ? -1 : 1);
    // keep keyboard focus on the centred book if it was on a book
    if (wasOnBook) root.querySelector(".book.is-center")?.focus({ preventScroll: true });
  });

  load();
}
