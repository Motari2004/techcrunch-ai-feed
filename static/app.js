const state = { articles: [], selected: null, loading: true };

const els = {
  list: document.getElementById("articleList"),
  count: document.getElementById("count"),
  status: document.getElementById("status"),
  refresh: document.getElementById("refreshBtn"),
  image: document.getElementById("previewImage"),
  title: document.getElementById("previewTitle"),
  meta: document.getElementById("previewMeta"),
  summary: document.getElementById("previewSummary"),
  open: document.getElementById("openLink"),
  copyLink: document.getElementById("copyLink"),
  copyImage: document.getElementById("copyImage"),
  toast: document.getElementById("toast"),
};

function proxied(url) {
  return url ? `/api/image?url=${encodeURIComponent(url)}` : "";
}

function showToast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => els.toast.classList.remove("show"), 1800);
}

function skeletonRows(n = 6) {
  const rows = [];
  for (let i = 0; i < n; i++) {
    rows.push(`
      <li class="skeleton-row">
        <div class="skeleton-thumb"></div>
        <div class="skeleton-lines">
          <div class="skeleton-line"></div>
          <div class="skeleton-line short"></div>
        </div>
      </li>`);
  }
  els.list.innerHTML = rows.join("");
}

async function loadArticles() {
  const res = await fetch("/api/articles");
  const data = await res.json();
  state.articles = data.articles || [];
  state.loading = !!data.loading;
  render();
}

function render() {
  els.count.textContent = state.articles.length;
  if (state.loading && !state.articles.length) {
    skeletonRows();
    els.status.textContent = "Loading…";
    return;
  }
  if (!state.articles.length) {
    els.list.innerHTML = '<li class="placeholder">No articles yet. Hit Refresh.</li>';
    els.status.textContent = "Empty";
    return;
  }

  els.list.innerHTML = "";
  for (const a of state.articles) {
    const li = document.createElement("li");
    li.dataset.id = a.id;
    if (state.selected && state.selected.id === a.id) li.classList.add("active");

    const img = document.createElement("img");
    img.alt = "";
    img.loading = "lazy";
    if (a.thumb) {
      img.src = proxied(a.thumb);
      img.onerror = () => { img.style.visibility = "hidden"; };
    } else {
      img.style.visibility = "hidden";
    }

    const box = document.createElement("div");
    const t = document.createElement("div");
    t.className = "title";
    t.textContent = a.title;
    const m = document.createElement("div");
    m.className = "meta";
    m.textContent = a.published || "";
    box.append(t, m);
    li.append(img, box);
    li.addEventListener("click", () => select(a));
    els.list.appendChild(li);
  }

  els.status.textContent = state.loading ? "Refreshing…" : `${state.articles.length} articles`;
}

function select(a) {
  state.selected = a;
  document.querySelectorAll(".article-list li").forEach((li) => {
    li.classList.toggle("active", li.dataset.id === a.id);
  });

  els.title.textContent = a.title;
  els.meta.textContent = a.published || "";
  els.summary.textContent = a.summary || "";
  els.open.href = a.link || "#";

  if (a.image) {
    els.image.classList.remove("is-placeholder");
    els.image.innerHTML = `<img src="${proxied(a.image)}" alt="">`;
  } else {
    els.image.classList.add("is-placeholder");
    els.image.innerHTML = "<span>(no image)</span>";
  }
  els.image.scrollIntoView({ block: "nearest" });
}

async function refresh() {
  els.refresh.disabled = true;
  els.status.textContent = "Refreshing…";
  await fetch("/api/refresh", { method: "POST" });
  const t = setInterval(async () => {
    await loadArticles();
    if (!state.loading) {
      clearInterval(t);
      els.refresh.disabled = false;
      showToast("Feed updated");
    }
  }, 900);
}

els.refresh.addEventListener("click", refresh);

els.copyLink.addEventListener("click", async () => {
  if (!state.selected) return;
  await navigator.clipboard.writeText(state.selected.link);
  showToast("Link copied");
});

els.copyImage.addEventListener("click", async () => {
  if (!state.selected) return;
  const url = state.selected.post_image;
  if (!url) { showToast("No image for this article"); return; }
  await navigator.clipboard.writeText(url);
  showToast("Image URL copied");
});

// ---- Auto-Poster Control Panel ----
async function loadBotStatus() {
  try {
    const res = await fetch("/api/bot-status");
    const data = await res.json();
    const statusText = document.getElementById("botStatusText");
    if (data.ok) {
      statusText.textContent = `Posted today: ${data.posts_today} / ${data.max_posts}`;
      statusText.style.color = ""; // Reset color
    } else {
      statusText.textContent = "Database Error: " + data.error;
      statusText.style.color = "red";
    }
  } catch (e) {
    console.error(e);
    const statusText = document.getElementById("botStatusText");
    if (statusText) statusText.textContent = "Failed to connect to server.";
  }
}

const triggerBtn = document.getElementById("triggerAutoBtn");
if (triggerBtn) {
  triggerBtn.addEventListener("click", async (e) => {
    const btn = e.target;
    btn.disabled = true;
    btn.textContent = "Checking...";
    
    try {
      const res = await fetch("/api/trigger-auto", { method: "POST" });
      const data = await res.json();
      
      if (data.ok) {
        showToast(data.message || "Check complete");
        loadBotStatus(); 
        loadArticles();  
      } else {
        showToast("Error: " + data.error);
      }
    } catch (err) {
      showToast("Request failed");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Auto-Check Now";
    }
  });
}

loadBotStatus();
loadArticles();
