function makeDialogDraggable(dlg) {
  if (!dlg || dlg.dataset.dragBound) return;
  dlg.dataset.dragBound = "1";
  dlg.classList.add("dlg-move");
  let dragging = false;
  let startX = 0;
  let startY = 0;
  let origX = 0;
  let origY = 0;
  const onMove = (e) => {
    if (!dragging) return;
    const w = dlg.offsetWidth;
    const x = origX + e.clientX - startX;
    const y = origY + e.clientY - startY;
    dlg.style.left = Math.min(Math.max(8 - w + 80, x), window.innerWidth - 80) + "px";
    dlg.style.top = Math.min(Math.max(0, y), window.innerHeight - 40) + "px";
  };
  const onUp = () => {
    dragging = false;
    dlg.classList.remove("dlg-dragging");
    document.removeEventListener("mousemove", onMove);
    document.removeEventListener("mouseup", onUp);
  };
  dlg.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    if (e.target.closest("button, input, select, textarea, a")) return;
    const rect = dlg.getBoundingClientRect();
    dlg.classList.add("dlg-pos", "dlg-dragging");
    dlg.style.left = rect.left + "px";
    dlg.style.top = rect.top + "px";
    startX = e.clientX;
    startY = e.clientY;
    origX = rect.left;
    origY = rect.top;
    dragging = true;
    document.addEventListener("mousemove", onMove);
    document.addEventListener("mouseup", onUp);
    e.preventDefault();
  });
}

const PNSAdmin = {
  async records() {
    const metaRes = await fetch("/api/meta");
    const meta = await metaRes.json();
    const groups = meta.groups || [];
    const tabs = meta.tabs || [];
    const categories = meta.categories || [];
    const fill = (sel, items, vk, lk, cur) => {
      if (!sel) return;
      sel.innerHTML = (items || [])
        .map((it) => `<option value="${it[vk]}" ${it[vk] === cur ? "selected" : ""}>${it[lk]}</option>`)
        .join("");
    };
    fill(document.querySelector("#group_id"), groups, "group_id", "name_ko");
    fill(
      document.querySelector("#category_type"),
      categories.map((c) => ({ id: c, name: c })),
      "id",
      "name"
    );
    const syncTabs = () => {
      const gid = document.querySelector("#group_id").value;
      fill(
        document.querySelector("#web_tab_id"),
        tabs.filter((t) => t.group_id === gid),
        "web_tab_id",
        "name_ko"
      );
    };
    document.querySelector("#group_id").addEventListener("change", syncTabs);
    syncTabs();

    const visBox = document.querySelector("#historyVisible");
    const visMsg = document.querySelector("#historyVisMsg");
    if (visBox) {
      fetch("/api/page-settings")
        .then((r) => r.json())
        .then((s) => {
          visBox.checked = !!s.history_visible;
        });
      document.querySelector("#saveHistoryVis").onclick = async () => {
        const out = await (
          await fetch("/api/admin/page-settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ history_visible: visBox.checked }),
          })
        ).json();
        if (visMsg) visMsg.textContent = out.ok ? "저장했습니다. 홈을 새로고침하면 반영됩니다." : out.error || "저장 실패";
      };
    }

    const esc = (s) =>
      String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const tbody = document.querySelector("#tbody");
    const load = async () => {
      const q = (document.querySelector("#q")?.value || "").trim();
      const res = await fetch(`/api/admin/records?q=${encodeURIComponent(q)}`);
      const data = await res.json();
      if (!data.ok) {
        tbody.innerHTML = `<tr><td colspan="10">${data.error || "목록을 불러오지 못했습니다."}</td></tr>`;
        return;
      }
      const groupName = (gid) => {
        const g = groups.find((x) => x.group_id === gid);
        return g ? g.name_ko : gid || "";
      };
      tbody.innerHTML = (data.items || [])
        .map((r) => {
          const plain = (v) => {
            const t = esc(v);
            return `<td class="cell-plain" title="${t}">${t}</td>`;
          };
          const full = (v) => {
            const t = esc(v);
            return `<td class="cell-full">${t}</td>`;
          };
          const id = esc(r.row_id);
          return `<tr>
          ${plain(r.row_id)}
          ${full(groupName(r.group_id))}
          ${plain(r.web_tab_id)}
          ${full(r.category_type)}
          ${full(r.target_models)}
          ${plain(r.symptom_ko)}
          ${full(r.cause_ko)}
          ${full(r.action_ko)}
          <td>${r.is_new ? "NEW" : ""}</td>
          <td><div class="row-actions"><button type="button" data-e="${id}">수정</button><button type="button" data-d="${id}">삭제</button></div></td>
        </tr>`;
        })
        .join("");
      tbody.querySelectorAll("[data-e]").forEach((b) => {
        b.onclick = () => openDlg(data.items.find((x) => x.row_id === b.dataset.e));
      });
      tbody.querySelectorAll("[data-d]").forEach((b) => {
        b.onclick = async () => {
          if (!confirm("삭제할까요? 행ID는 재사용되지 않습니다.")) return;
          await fetch(`/api/admin/records/${b.dataset.d}`, { method: "DELETE" });
          load();
        };
      });
    };

    const dlg = document.querySelector("#dlg");
    const frm = document.querySelector("#frm");
    const openDlg = (rec) => {
      frm.reset();
      document.querySelector("#dlgTitle").textContent = rec ? rec.row_id : "신규 등록";
      [
        "row_id",
        "group_id",
        "web_tab_id",
        "category_type",
        "target_models",
        "official_tech_class",
        "power_type",
        "symptom_ko",
        "cause_ko",
        "action_ko",
        "symptom_en",
        "cause_en",
        "action_en",
      ].forEach((k) => {
        const el = document.querySelector("#" + k);
        if (el) el.value = rec ? rec[k] || "" : "";
      });
      document.querySelector("#is_new").checked = !!(rec && rec.is_new);
      if (rec) {
        document.querySelector("#group_id").value = rec.group_id;
        syncTabs();
        document.querySelector("#web_tab_id").value = rec.web_tab_id;
      }
      dlg.classList.remove("dlg-pos");
      dlg.style.left = "";
      dlg.style.top = "";
      dlg.showModal();
    };

    makeDialogDraggable(dlg);

    document.querySelector("#btnNew").onclick = () => openDlg(null);
    document.querySelector("#btnCancel").onclick = () => dlg.close();
    document.querySelector("#q").oninput = load;
    frm.onsubmit = async (ev) => {
      ev.preventDefault();
      const payload = Object.fromEntries(new FormData(frm).entries());
      payload.is_new = document.querySelector("#is_new").checked ? "1" : "0";
      const rowId = payload.row_id;
      const res = await fetch(rowId ? `/api/admin/records/${rowId}` : "/api/admin/records", {
        method: rowId ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!data.ok) {
        alert(data.error || "저장 실패");
        return;
      }
      dlg.close();
      load();
    };
    await load();
  },

  async groups() {
    const groupDlg = document.querySelector("#groupDlg");
    const tabDlg = document.querySelector("#tabDlg");

    const render = async () => {
      const data = await (await fetch("/api/admin/groups")).json();
      const groups = data.groups || [];
      const tabs = data.tabs || [];
      document.querySelector("#groupList").innerHTML = groups
        .map(
          (g) => `<li><div><strong>${g.name_ko}</strong><br><small>${g.group_id} · ${g.name_en || ""}</small></div>
         <div class="row-actions"><button type="button" data-eg="${g.group_id}">수정</button><button type="button" data-dg="${g.group_id}">삭제</button></div></li>`
        )
        .join("");
      document.querySelector("#tabList").innerHTML = tabs
        .map(
          (t) => `<li><div><strong>${t.name_ko}</strong><br><small>${t.web_tab_id} → ${t.group_id}</small></div>
         <div class="row-actions"><button type="button" data-et="${t.web_tab_id}">이동/수정</button><button type="button" data-dt="${t.web_tab_id}">삭제</button></div></li>`
        )
        .join("");
      const gSel = document.querySelector("#tab_group_id");
      if (gSel) {
        gSel.innerHTML = groups
          .map((g) => `<option value="${g.group_id}">${g.name_ko} (${g.group_id})</option>`)
          .join("");
      }
      document.querySelectorAll("[data-eg]").forEach((b) => {
        b.onclick = () => {
          const g = groups.find((x) => x.group_id === b.dataset.eg);
          document.querySelector("#g_mode").value = "edit";
          document.querySelector("#g_id").value = g.group_id;
          document.querySelector("#g_id").readOnly = true;
          document.querySelector("#g_name_ko").value = g.name_ko;
          document.querySelector("#g_name_en").value = g.name_en || "";
          document.querySelector("#g_sort").value = g.sort_order;
          document.querySelector("#groupDlgTitle").textContent = "그룹 수정";
          groupDlg.showModal();
        };
      });
      document.querySelectorAll("[data-et]").forEach((b) => {
        b.onclick = () => {
          const t = tabs.find((x) => x.web_tab_id === b.dataset.et);
          document.querySelector("#t_mode").value = "edit";
          document.querySelector("#t_id").value = t.web_tab_id;
          document.querySelector("#t_id").readOnly = true;
          document.querySelector("#tab_group_id").value = t.group_id;
          document.querySelector("#t_name_ko").value = t.name_ko;
          document.querySelector("#t_name_en").value = t.name_en || "";
          document.querySelector("#tabDlgTitle").textContent = "탭 수정";
          tabDlg.showModal();
        };
      });
      document.querySelectorAll("[data-dg]").forEach((b) => {
        b.onclick = async () => {
          if (!confirm("이 그룹을 삭제할까요? 소속 탭도 함께 삭제됩니다. 증상 데이터는 유지됩니다.")) return;
          const res = await fetch(`/api/admin/groups/${encodeURIComponent(b.dataset.dg)}`, { method: "DELETE" });
          const out = await res.json();
          if (!out.ok) {
            alert(out.error || "삭제 실패");
            return;
          }
          render();
        };
      });
      document.querySelectorAll("[data-dt]").forEach((b) => {
        b.onclick = async () => {
          if (!confirm("이 기종 탭을 삭제할까요? 증상 데이터는 유지됩니다.")) return;
          const res = await fetch(`/api/admin/tabs/${encodeURIComponent(b.dataset.dt)}`, { method: "DELETE" });
          const out = await res.json();
          if (!out.ok) {
            alert(out.error || "삭제 실패");
            return;
          }
          render();
        };
      });
    };

    document.querySelector("#newGroup").onclick = () => {
      document.querySelector("#g_mode").value = "create";
      document.querySelector("#g_id").value = "";
      document.querySelector("#g_id").readOnly = false;
      document.querySelector("#g_name_ko").value = "";
      document.querySelector("#g_name_en").value = "";
      document.querySelector("#g_sort").value = "";
      document.querySelector("#groupDlgTitle").textContent = "그룹 추가";
      groupDlg.showModal();
    };
    document.querySelector("#newTab").onclick = () => {
      document.querySelector("#t_mode").value = "create";
      document.querySelector("#t_id").value = "";
      document.querySelector("#t_id").readOnly = false;
      document.querySelector("#t_name_ko").value = "";
      document.querySelector("#t_name_en").value = "";
      document.querySelector("#tabDlgTitle").textContent = "탭 추가";
      tabDlg.showModal();
    };
    document.querySelector("#g_cancel").onclick = () => groupDlg.close();
    document.querySelector("#t_cancel").onclick = () => tabDlg.close();

    document.querySelector("#groupForm").onsubmit = async (ev) => {
      ev.preventDefault();
      const group_id = document.querySelector("#g_id").value.trim();
      const payload = {
        group_id,
        name_ko: document.querySelector("#g_name_ko").value.trim(),
        name_en: document.querySelector("#g_name_en").value.trim(),
        sort_order: document.querySelector("#g_sort").value || undefined,
      };
      const mode = document.querySelector("#g_mode").value;
      const url = mode === "edit" ? `/api/admin/groups/${encodeURIComponent(group_id)}` : "/api/admin/groups";
      const res = await fetch(url, {
        method: mode === "edit" ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!data.ok) {
        alert(data.error || "저장 실패");
        return;
      }
      groupDlg.close();
      render();
    };

    document.querySelector("#tabForm").onsubmit = async (ev) => {
      ev.preventDefault();
      const web_tab_id = document.querySelector("#t_id").value.trim();
      const payload = {
        web_tab_id,
        group_id: document.querySelector("#tab_group_id").value,
        name_ko: document.querySelector("#t_name_ko").value.trim(),
        name_en: document.querySelector("#t_name_en").value.trim(),
      };
      const mode = document.querySelector("#t_mode").value;
      const url = mode === "edit" ? `/api/admin/tabs/${encodeURIComponent(web_tab_id)}` : "/api/admin/tabs";
      const res = await fetch(url, {
        method: mode === "edit" ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!data.ok) {
        alert(data.error || "저장 실패");
        return;
      }
      tabDlg.close();
      render();
    };

    await render();
  },

  async excel() {
    const state = {
      trouble_db: { sheet: "", offset: 0 },
      category: { sheet: "", offset: 0 },
    };
    const fmtSize = (n) => {
      n = Number(n || 0);
      if (n < 1024) return n + " B";
      if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
      return (n / (1024 * 1024)).toFixed(1) + " MB";
    };
    const esc = (v) =>
      String(v ?? "").replace(/[&<>"]/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[m]));
    const renderMeta = (kind, file) => {
      const el = document.querySelector("#meta-" + kind);
      if (!el) return;
      if (!file || !file.exists) {
        el.textContent = "아직 업로드된 파일이 없습니다.";
        return;
      }
      el.textContent = `${file.original_name || file.download_name} · ${fmtSize(file.size_bytes)} · ${file.uploaded_at || ""} · ${file.uploaded_by || ""}`;
    };
    const loadPreview = async (kind) => {
      const st = state[kind];
      const params = new URLSearchParams({ offset: String(st.offset), limit: "80" });
      if (st.sheet) params.set("sheet", st.sheet);
      const data = await (await fetch(`/api/admin/workbooks/${kind}/preview?${params}`)).json();
      if (!data.ok) {
        document.querySelector("#table-" + kind).innerHTML =
          `<tbody><tr><td>${esc(data.error || "미리보기 없음")}</td></tr></tbody>`;
        renderMeta(kind, null);
        return;
      }
      st.sheet = data.sheet;
      renderMeta(kind, data.file);
      document.querySelector("#sheets-" + kind).innerHTML = (data.sheets || [])
        .map((name) => `<button type="button" class="${name === data.sheet ? "on" : ""}" data-sheet="${esc(name)}">${esc(name)}</button>`)
        .join("");
      document.querySelectorAll("#sheets-" + kind + " button").forEach((btn) => {
        btn.onclick = () => {
          st.sheet = btn.dataset.sheet;
          st.offset = 0;
          loadPreview(kind);
        };
      });
      const rows = data.rows || [];
      if (!rows.length) {
        document.querySelector("#table-" + kind).innerHTML = "<tbody><tr><td>표시할 행이 없습니다.</td></tr></tbody>";
      } else {
        const head = rows[0].map((c) => `<th>${esc(c)}</th>`).join("");
        const body = rows
          .slice(1)
          .map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`)
          .join("");
        document.querySelector("#table-" + kind).innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`;
      }
      const from = data.total ? data.offset + 1 : 0;
      const to = Math.min(data.offset + rows.length, data.total);
      document.querySelector("#pager-" + kind).innerHTML =
        `<span>${from}–${to} / ${data.total}행</span>` +
        `<button type="button" data-nav="prev" ${data.offset <= 0 ? "disabled" : ""}>이전</button>` +
        `<button type="button" data-nav="next" ${data.offset + rows.length >= data.total ? "disabled" : ""}>다음</button>`;
      document.querySelectorAll("#pager-" + kind + " [data-nav]").forEach((btn) => {
        btn.onclick = () => {
          st.offset = btn.dataset.nav === "next" ? data.offset + 80 : Math.max(0, data.offset - 80);
          loadPreview(kind);
        };
      });
    };
    document.querySelectorAll(".up-form").forEach((form) => {
      form.onsubmit = async (ev) => {
        ev.preventDefault();
        const kind = form.dataset.kind;
        const log = document.querySelector("#log-" + kind);
        log.classList.add("show");
        log.textContent = "업로드 중...";
        const fd = new FormData(form);
        const data = await (await fetch(`/api/admin/workbooks/${kind}/upload`, { method: "POST", body: fd })).json();
        log.textContent = JSON.stringify(data.import || data, null, 2);
        state[kind].offset = 0;
        loadPreview(kind);
      };
    });
    loadPreview("trouble_db");
    loadPreview("category");
  },

  async audit() {
    const load = async () => {
      const q = (document.querySelector("#aq")?.value || "").trim();
      const data = await (await fetch(`/api/admin/audit?q=${encodeURIComponent(q)}`)).json();
      const items = data.items || [];
      document.querySelector("#alist").innerHTML = items.length
        ? items
            .map(
              (a) => `<article class="panel" style="margin-bottom:10px">
          <div class="toolbar" style="justify-content:space-between">
            <div>
              <strong>${a.action}</strong> · ${a.table_name} · ${a.record_pk}<br>
              <small>${a.actor} · ${a.created_at}</small>
            </div>
            <button type="button" data-del="${a.audit_id}">삭제</button>
          </div>
          <pre>BEFORE ${JSON.stringify(a.before_json, null, 2)}\nAFTER ${JSON.stringify(a.after_json, null, 2)}</pre>
        </article>`
            )
            .join("")
        : '<p style="color:#6b6670">표시할 이력이 없습니다.</p>';
      document.querySelectorAll("[data-del]").forEach((btn) => {
        btn.onclick = async () => {
          if (!confirm("이 이력을 삭제할까요?")) return;
          await fetch(`/api/admin/audit/${btn.dataset.del}`, { method: "DELETE" });
          load();
        };
      });
    };
    document.querySelector("#aq").oninput = load;
    document.querySelector("#auditClear").onclick = async () => {
      if (!confirm("변경 이력을 모두 삭제할까요?")) return;
      await fetch("/api/admin/audit", { method: "DELETE" });
      load();
    };
    load();
  },

  async backup() {
    const fmt = (n) => {
      n = Number(n || 0);
      if (n < 1024) return n + " B";
      if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
      return (n / (1024 * 1024)).toFixed(1) + " MB";
    };
    const setMsg = (id, text) => {
      const el = document.querySelector(id);
      if (el) el.textContent = text || "";
    };
    const card = (label, value) =>
      `<div class="mon-card"><small>${label}</small><strong>${value || "-"}</strong></div>`;
    const load = async () => {
      const data = await (await fetch("/api/admin/backups")).json();
      document.querySelector("#autoDaily").checked = !!data.auto_daily;
      document.querySelector("#bakHour").value = data.hour ?? 2;
      document.querySelector("#bakMinute").value = data.minute ?? 0;
      document.querySelector("#bakKeep").value = data.keep_days ?? 30;
      const badge = document.querySelector("#monBadge");
      if (!data.auto_daily) {
        badge.textContent = "자동 백업 꺼짐";
        badge.className = "mon-badge off";
      } else if (data.today_auto_done) {
        badge.textContent = "오늘 일일 백업 완료";
        badge.className = "mon-badge";
      } else {
        badge.textContent = "오늘 일일 백업 대기";
        badge.className = "mon-badge wait";
      }
      document.querySelector("#monCards").innerHTML =
        card("자동 백업", data.auto_daily ? "사용" : "중지") +
        card("매일 실행 시각", data.run_time || "-") +
        card("다음 예정", data.auto_daily ? data.next_run : "-") +
        card("보관 기간", `${data.keep_days || 30}일`) +
        card("최근 성공", data.last_success || "-") +
        card("최근 파일", data.last_file || "-");
      const items = data.items || [];
      const tbody = document.querySelector("#backupTable tbody");
      tbody.innerHTML = items.length
        ? items
            .map(
              (b) => `<tr>
            <td>${b.kind}</td>
            <td>${b.file_name}</td>
            <td>${fmt(b.size_bytes)}</td>
            <td>${b.created_at}</td>
            <td class="row-actions">
              <a class="btn" href="/api/admin/backups/${encodeURI(b.file_name)}/download">다운로드</a>
              <button type="button" data-delb="${b.file_name}">삭제</button>
              <button type="button" data-restore="${b.file_name}">복원</button>
            </td>
          </tr>`
            )
            .join("")
        : `<tr><td colspan="5">저장된 백업이 없습니다.</td></tr>`;
      tbody.querySelectorAll("[data-delb]").forEach((btn) => {
        btn.onclick = async () => {
          if (!confirm("이 백업 파일을 삭제할까요? 운영 DB는 그대로 둡니다.")) return;
          const out = await (await fetch(`/api/admin/backups/${encodeURI(btn.dataset.delb)}`, { method: "DELETE" })).json();
          if (!out.ok) alert(out.error || "삭제 실패");
          load();
        };
      });
      tbody.querySelectorAll("[data-restore]").forEach((btn) => {
        btn.onclick = async () => {
          if (!confirm("이 백업으로 운영 DB를 덮어쓸까요? 복원 전에 현재 DB를 수동 백업하는 것을 권장합니다.")) return;
          const out = await (await fetch(`/api/admin/backups/${encodeURI(btn.dataset.restore)}/restore`, { method: "POST" })).json();
          alert(out.ok ? "복원했습니다. 화면을 새로고침하세요." : out.error || "복원 실패");
          load();
        };
      });
      const history = data.history || [];
      const hbody = document.querySelector("#historyTable tbody");
      hbody.innerHTML = history.length
        ? history
            .map((h) => {
              const ok = h.result !== "실패";
              return `<tr>
            <td>${h.created_at}</td>
            <td>${h.kind || "-"}</td>
            <td class="${ok ? "res-ok" : "res-fail"}">${h.result || "-"}</td>
            <td>${h.file_name || "—"}</td>
            <td>${h.file_name ? fmt(h.size_bytes) : "—"}</td>
            <td>${h.error || "—"}</td>
          </tr>`;
            })
            .join("")
        : `<tr><td colspan="6">실행 이력이 없습니다.</td></tr>`;
    };
    document.querySelector("#saveAuto").onclick = async () => {
      const out = await (
        await fetch("/api/admin/backups/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            auto_daily: document.querySelector("#autoDaily").checked,
            hour: document.querySelector("#bakHour").value,
            minute: document.querySelector("#bakMinute").value,
            keep_days: document.querySelector("#bakKeep").value,
          }),
        })
      ).json();
      setMsg("#autoMeta", out.ok ? "설정을 저장했습니다." : out.error || "저장 실패");
      load();
    };
    document.querySelector("#backupNow").onclick = async () => {
      setMsg("#manualMsg", "백업 중...");
      const out = await (await fetch("/api/admin/backup", { method: "POST" })).json();
      setMsg("#manualMsg", out.ok ? `저장됨: ${out.file_name || ""}` : out.error || "백업 실패");
      load();
    };
    await load();
  },

  async disclaimer() {
    const set = (id, v) => {
      const el = document.querySelector(id);
      if (el) el.value = v || "";
    };
    const get = (id) => (document.querySelector(id)?.value || "").trim();
    const res = await fetch("/api/disclaimer");
    const data = await res.json();
    const ko = data.ko || {};
    const en = data.en || {};
    set("#ko_title", ko.title);
    set("#ko_lead", ko.lead);
    set("#ko_body", ko.body);
    set("#ko_ok", ko.ok);
    set("#en_title", en.title);
    set("#en_lead", en.lead);
    set("#en_body", en.body);
    set("#en_ok", en.ok);
    document.querySelector("#discForm").onsubmit = async (e) => {
      e.preventDefault();
      const out = await (
        await fetch("/api/admin/disclaimer", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ko: { title: get("#ko_title"), lead: get("#ko_lead"), body: get("#ko_body"), ok: get("#ko_ok") },
            en: { title: get("#en_title"), lead: get("#en_lead"), body: get("#en_body"), ok: get("#en_ok") },
          }),
        })
      ).json();
      const msg = document.querySelector("#discMsg");
      if (msg) msg.textContent = out.ok ? "저장했습니다. 홈을 새로고침하면 반영됩니다." : out.error || "저장 실패";
    };
  },

  async usage(kind) {
    const box = document.querySelector("#usageBody");
    if (!box) return;
    const esc = (s) =>
      String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const res = await fetch(`/api/admin/usage/${encodeURIComponent(kind || "overview")}`);
    const data = await res.json();
    if (!data.ok) {
      box.innerHTML = `<p class="file-meta">${esc(data.error || "불러오지 못했습니다.")}</p>`;
      return;
    }
    if (kind === "overview") {
      box.innerHTML = `
        <div class="mon-grid">
          <div class="mon-card"><small>오늘 접속</small><strong>${data.visits_today || 0}</strong></div>
          <div class="mon-card"><small>오늘 고유 세션</small><strong>${data.sessions_today || 0}</strong></div>
          <div class="mon-card"><small>오늘 검색</small><strong>${data.searches_today || 0}</strong></div>
        </div>
        <p class="file-meta">오늘 가장 많이 본 메뉴: <strong>${esc(data.top_menu || "-")}</strong> (${data.top_menu_count || 0}회)</p>
        <h2>최근 이용</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>시각</th><th>구분</th><th>메뉴</th><th>검색어</th><th>세션</th><th>IP</th></tr></thead>
          <tbody>${
            (data.recent || []).length
              ? data.recent
                  .map(
                    (r) => `<tr>
              <td>${esc(r.created_at)}</td>
              <td>${esc(r.event_type)}</td>
              <td>${esc(r.menu_label || r.menu_id || "-")}</td>
              <td>${esc(r.query || "—")}</td>
              <td>${esc((r.session_id || "").slice(0, 8) || "—")}</td>
              <td>${esc(r.ip || "—")}</td>
            </tr>`
                  )
                  .join("")
              : `<tr><td colspan="6">아직 기록이 없습니다. 홈을 방문하면 쌓입니다.</td></tr>`
          }</tbody>
        </table></div>`;
      return;
    }
    if (kind === "visits") {
      box.innerHTML = `<h2>접속·메뉴 로그</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>시각</th><th>구분</th><th>메뉴</th><th>세션</th><th>IP</th><th>언어</th></tr></thead>
          <tbody>${
            (data.items || []).length
              ? data.items
                  .map(
                    (r) => `<tr>
              <td>${esc(r.created_at)}</td>
              <td>${esc(r.event_type)}</td>
              <td>${esc(r.menu_label || r.menu_id || "-")}</td>
              <td>${esc((r.session_id || "").slice(0, 8) || "—")}</td>
              <td>${esc(r.ip || "—")}</td>
              <td>${esc(r.lang || "—")}</td>
            </tr>`
                  )
                  .join("")
              : `<tr><td colspan="6">기록이 없습니다.</td></tr>`
          }</tbody>
        </table></div>`;
      return;
    }
    if (kind === "menus") {
      box.innerHTML = `<h2>메뉴별 이용 횟수 (최근 30일)</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>메뉴</th><th>횟수</th></tr></thead>
          <tbody>${
            (data.items || []).length
              ? data.items.map((r) => `<tr><td>${esc(r.menu_label)}</td><td>${r.count}</td></tr>`).join("")
              : `<tr><td colspan="2">기록이 없습니다.</td></tr>`
          }</tbody>
        </table></div>`;
      return;
    }
    if (kind === "searches") {
      box.innerHTML = `<h2>검색어 로그</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>시각</th><th>검색어</th><th>세션</th><th>IP</th></tr></thead>
          <tbody>${
            (data.items || []).length
              ? data.items
                  .map(
                    (r) => `<tr>
              <td>${esc(r.created_at)}</td>
              <td>${esc(r.query)}</td>
              <td>${esc((r.session_id || "").slice(0, 8) || "—")}</td>
              <td>${esc(r.ip || "—")}</td>
            </tr>`
                  )
                  .join("")
              : `<tr><td colspan="4">검색 기록이 없습니다.</td></tr>`
          }</tbody>
        </table></div>`;
      return;
    }
    if (kind === "popular") {
      box.innerHTML = `<h2>많이 찾은 메뉴 (최근 ${data.days || 30}일)</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>메뉴</th><th>횟수</th></tr></thead>
          <tbody>${
            (data.menus || []).length
              ? data.menus.map((r) => `<tr><td>${esc(r.menu_label)}</td><td>${r.count}</td></tr>`).join("")
              : `<tr><td colspan="2">기록이 없습니다.</td></tr>`
          }</tbody>
        </table></div>
        <h2>많이 검색한 단어</h2>
        <div class="table-wrap"><table class="mon-table">
          <thead><tr><th>검색어</th><th>횟수</th></tr></thead>
          <tbody>${
            (data.queries || []).length
              ? data.queries.map((r) => `<tr><td>${esc(r.query)}</td><td>${r.n}</td></tr>`).join("")
              : `<tr><td colspan="2">기록이 없습니다.</td></tr>`
          }</tbody>
        </table></div>`;
    }
  },
};
