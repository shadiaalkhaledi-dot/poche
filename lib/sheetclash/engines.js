/* Sheet Clash engines: pure functions over the saved runs. No DOM here, so Node can test them.
   Each engine: { id, title, run(runs, opts) -> findings[] }. Add one to ENGINES and every tab can use it.
   A finding: { rule, severity, model, uid, run, msg }.
   Number normalization matches lib/poche_sheetcheck.py norm_number (shared fixture keeps them in step). */
var SC = (function () {
  function norm(s) {
    return String(s || "").trim().toUpperCase().replace(/\s+/g, " ").replace(/\d+/g, function (d) { return String(parseInt(d, 10)); });
  }
  function natural(a, b) { return String(a).localeCompare(String(b), undefined, { numeric: true }); }
  function key(s) { return s.model + "|" + s.uid; }
  function loadedSet(run) {
    var o = {};
    run.models.forEach(function (m) { if (m.loaded !== false) o[m.key] = true; });
    return o;
  }
  /* run: one run, or all of them: then the newest that has the model answers. A cloud link that isn't loaded
     has no id to go by, so the latest run doesn't know the model its older sheets came from. */
  function newest(run, get) {
    var runs = [].concat(run);
    for (var i = runs.length - 1; i >= 0; i--) { var v = get(runs[i]); if (v) return v; }
    return null;
  }
  function modelName(run, k) {
    return newest(run, function (r) { return (r.models.filter(function (m) { return m.key === k; })[0] || {}).name; }) || k;
  }
  function discipline(run, k) {
    return newest(run, function (r) { return ((r.result && r.result.models && r.result.models[k]) || {}).discipline; }) || "Unassigned";
  }

  /* every sheet identity (model + UniqueId) with its state in each run: null where it wasn't there */
  function identities(runs) {
    var ids = {}, order = [];
    runs.forEach(function (run, i) {
      run.sheets.forEach(function (s) {
        var k = key(s);
        if (!ids[k]) { ids[k] = { key: k, model: s.model, uid: s.uid, hist: [] }; order.push(k); }
        ids[k].hist[i] = { number: s.number, name: s.name, collection: s.collection || "", norm: norm(s.number), sheet: s };
      });
    });
    return order.map(function (k) {
      var id = ids[k];
      for (var i = 0; i < runs.length; i++) if (!id.hist[i]) id.hist[i] = null;
      return id;
    });
  }

  function f(rule, severity, model, uid, run, msg) { return { rule: rule, severity: severity, model: model, uid: uid, run: run, msg: msg }; }

  var ENGINES = [
    { id: "current", title: "Current state", run: function (runs) {
        var last = runs[runs.length - 1];
        return last ? (last.result.flags || []).map(function (x) { return f(x.rule, x.severity, x.model, x.uid, last.run_id, x.msg); }) : [];
      } },
    { id: "identity", title: "What changed between runs", run: function (runs) {
        var out = [], ids = identities(runs);
        for (var i = 1; i < runs.length; i++) {
          var cur = runs[i], loaded = loadedSet(cur);
          ids.forEach(function (id) {
            var a = id.hist[i - 1], b = id.hist[i];
            if (a && !b) {
              if (loaded[id.model]) out.push(f("HIST-DELETED", "Info", id.model, id.uid, cur.run_id, a.number + " " + a.name));
              return;                                     // model not loaded: not a deletion
            }
            if (!a && b) {
              var seenBefore = id.hist.slice(0, i - 1).some(Boolean);
              if (!seenBefore) out.push(f("HIST-NEW", "Info", id.model, id.uid, cur.run_id, b.number + " " + b.name));
              return;
            }
            if (!a || !b) return;
            if (a.norm !== b.norm) out.push(f("HIST-RENUM", "Warn", id.model, id.uid, cur.run_id, a.number + " → " + b.number));
            else if (a.number !== b.number) out.push(f("SAME-SHEET", "Info", id.model, id.uid, cur.run_id, a.number + " = " + b.number + " (same sheet, number written differently)"));
            if (a.name.trim() !== b.name.trim()) out.push(f("HIST-RENAME", "Info", id.model, id.uid, cur.run_id, a.name + " → " + b.name));
            if (a.collection !== b.collection) out.push(f("HIST-MOVED-COL", "Info", id.model, id.uid, cur.run_id, (a.collection || "no collection") + " → " + (b.collection || "no collection")));
            if (a.norm !== b.norm) {
              var revA = (a.sheet.revisions || []).length, revB = (b.sheet.revisions || []).length;
              if (revB <= revA) out.push(f("HIST-RENUM-NOREV", "Warn", id.model, id.uid, cur.run_id, a.number + " → " + b.number + " with no new revision"));
            }
          });
        }
        return out;
      } },
    { id: "reuse", title: "Numbers reused by a different sheet", run: function (runs) {
        var out = [];
        for (var i = 1; i < runs.length; i++) {
          var prev = {}, cur = runs[i];
          runs[i - 1].sheets.forEach(function (s) { prev[s.model + "|" + norm(s.number)] = s; });
          cur.sheets.forEach(function (s) {
            var p = prev[s.model + "|" + norm(s.number)];
            if (p && p.uid !== s.uid) {
              var pStill = cur.sheets.some(function (x) { return x.model === p.model && x.uid === p.uid && norm(x.number) === norm(s.number); });
              if (!pStill) out.push(f("HIST-REUSE", "Block", s.model, s.uid, cur.run_id, s.number + " was “" + p.name + "”, now “" + s.name + "”"));
            }
          });
        }
        return out;
      } },
    { id: "links", title: "Models that went missing", run: function (runs) {
        var out = [];
        for (var i = 1; i < runs.length; i++) {
          var was = loadedSet(runs[i - 1]), now = loadedSet(runs[i]);
          Object.keys(was).forEach(function (k) {
            if (!now[k]) out.push(f("HIST-LINK-MISSING", "Warn", k, null, runs[i].run_id, modelName(runs[i - 1], k) + " was loaded, now isn't: its sheets are not counted as deleted"));
          });
        }
        return out;
      } },
    { id: "moved", title: "Sheets that moved to another model", run: function (runs) {
        var out = [];
        for (var i = 1; i < runs.length; i++) {
          var prev = runs[i - 1], cur = runs[i];
          var curKeys = {}; cur.sheets.forEach(function (s) { curKeys[key(s)] = true; });
          var prevKeys = {}; prev.sheets.forEach(function (s) { prevKeys[key(s)] = true; });
          var gone = prev.sheets.filter(function (s) { return !curKeys[key(s)] && loadedSet(cur)[s.model]; });
          cur.sheets.forEach(function (s) {
            if (prevKeys[key(s)]) return;
            gone.forEach(function (g) {
              if (g.model !== s.model && norm(g.number) === norm(s.number) && g.name.trim().toUpperCase() === s.name.trim().toUpperCase()
                  && discipline(prev, g.model) === discipline(cur, s.model))
                out.push(f("HIST-MOVED-MODEL", "Info", s.model, s.uid, cur.run_id, s.number + " probably moved from " + modelName(prev, g.model)));
            });
          });
        }
        return out;
      } },
  ];

  function runAll(runs) {
    var all = {};
    ENGINES.forEach(function (e) { all[e.id] = e.run(runs); });
    return all;
  }

  /* the last run whose label marks an issue (any label counts) */
  function baselineIndex(runs) {
    for (var i = runs.length - 2; i >= 0; i--) if (runs[i].label) return i;
    return -1;
  }

  /* changes between two runs (Run vs run, and Since last issue) */
  function diff(runs, i, j) {
    var a = {}, b = {}, out = [];
    runs[i].sheets.forEach(function (s) { a[key(s)] = s; });
    runs[j].sheets.forEach(function (s) { b[key(s)] = s; });
    var loaded = loadedSet(runs[j]);
    Object.keys(b).forEach(function (k) {
      var x = a[k], y = b[k];
      if (!x) out.push({ kind: "added", model: y.model, uid: y.uid, before: null, after: y });
      else if (norm(x.number) !== norm(y.number) || x.name.trim() !== y.name.trim())
        out.push({ kind: norm(x.number) !== norm(y.number) ? (x.name.trim() !== y.name.trim() ? "renumbered and renamed" : "renumbered") : "renamed",
                   model: y.model, uid: y.uid, before: x, after: y });
    });
    Object.keys(a).forEach(function (k) {
      if (!b[k] && loaded[a[k].model]) out.push({ kind: "removed", model: a[k].model, uid: a[k].uid, before: a[k], after: null });
    });
    out.sort(function (p, q) { return natural((p.after || p.before).number, (q.after || q.before).number); });
    return out;
  }

  /* word-level diff: old words <del>, new words <mark>, commas as separate words */
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function wdiff(a, b) {
    var tk = function (s) { return String(s || "").replace(/,/g, " , ").split(/\s+/).filter(Boolean); };
    var A = tk(a), B = tk(b), m = A.length, n = B.length, T = [];
    for (var i = 0; i <= m; i++) { T.push([]); for (var j = 0; j <= n; j++) T[i].push(0); }
    for (i = m - 1; i >= 0; i--) for (j = n - 1; j >= 0; j--) T[i][j] = A[i] === B[j] ? T[i + 1][j + 1] + 1 : Math.max(T[i + 1][j], T[i][j + 1]);
    var out = [], del = []; i = 0; j = 0;
    var flush = function () { if (del.length) { out.push("<del>" + esc(del.join(" ")) + "</del>"); del = []; } };
    while (i < m || j < n) {
      if (i < m && j < n && A[i] === B[j]) { flush(); out.push(esc(B[j])); i++; j++; }
      else if (j < n && (i >= m || T[i][j + 1] > T[i + 1][j])) { flush(); out.push("<mark>" + esc(B[j]) + "</mark>"); j++; }
      else { del.push(A[i]); i++; }
    }
    flush();
    return out.join(" ").replace(/ (<\/?(?:mark|del)>)?,/g, "$1,").replace(/ ,/g, ",");
  }

  return { norm: norm, natural: natural, identities: identities, ENGINES: ENGINES, runAll: runAll,
           baselineIndex: baselineIndex, diff: diff, wdiff: wdiff, esc: esc, modelName: modelName, discipline: discipline };
})();
if (typeof module !== "undefined") module.exports = SC;
