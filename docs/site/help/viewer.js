/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Online-Hilfe: zeigt die Handbücher (*.md / *.en.md) kapitelweise an.
   Quelle bleibt das Markdown (dieselben Dateien liest der Hilfe-Bot, helpkb.py).
   Ohne Abhängigkeiten; läuft in der App (/help/) und als statische Seite (Subdomain).

   Adressen: #<doc>            Handbuch-Übersicht (Einleitung + Kapitel)
             #<doc>/<anker>    Kapitel, das die Überschrift enthält; springt zu ihr */

// Anleitung „So funktioniert's“: in der App /guide, sonst der Nachbarordner (tools/export_guide.py setzt ihn um)
const GUIDE_URL = (window.PND_CFG && window.PND_CFG.guideUrl) || "../guide";
const guideHref = () => GUIDE_URL + (HLANG==="en" ? "/en/" : "/?lang=de");

// HLANG und setHelpLang bleiben global (assistant.js); der Rest liegt in der Funktion unten,
// damit i18n.js/helpbot.js auf derselben Seite keine Namen doppelt vergeben.
const HELP_LANGS = ["de","en"];
// Sprache nur in der App merken; die Webseite legt nichts auf dem Gerät ab (dort steht sie in ?lang=)
function keepLang(l){ if(window.PND_CFG && window.PND_CFG.inApp) localStorage.setItem("pnd_help_lang", l); }
let HLANG = (function(){
  try {
    const q = new URLSearchParams(location.search).get("lang");
    if(HELP_LANGS.includes(q)){ keepLang(q); return q; }
    const s = localStorage.getItem("pnd_help_lang"); if(HELP_LANGS.includes(s)) return s;
  } catch(e){}
  return (navigator.language||"de").toLowerCase().startsWith("de") ? "de" : "en";
})();
let setHelpLang;

(function(){
  const DOC_IDS = ["index","user-handbuch","admin-handbuch","ki-funktionen","schnittstellen","glossar"];
  const MANUALS = DOC_IDS.slice(1);
  const ONE_PAGE = ["index","glossar"];        // ohne Kapitelseiten
  const IN_APP = !!(window.PND_CFG && window.PND_CFG.inApp);
  const $ = id => document.getElementById(id);
  const content = $("content"), side = $("side"), scrim = $("scrim"), burger = $("burger"), q = $("q"), hits = $("hits");

  const UI = {
    de: { help:"Hilfe", skip:"Zum Inhalt springen", menu:"Inhaltsverzeichnis", close:"Schließen", top:"Nach oben",
      search:"Alle Handbücher durchsuchen", nav:"Handbücher", crumbs:"Pfad", pager:"Weitere Kapitel", prev:"Vorheriges Kapitel", next:"Nächstes Kapitel",
      guide:"So funktioniert’s", toApp:"Zum Board", toSite:"dispatcher-ai.de", version:v=>"Stand: Version "+v,
      loading:"Lädt …", copy:"Kopieren", copied:"Kopiert", zoom:a=>a+" vergrößern", term:"Begriff",
      none:s=>"Nichts gefunden zu „"+s+"“. Versuch einen kürzeren oder anderen Begriff"+(IN_APP?" oder frag den Hilfe-Assistenten unten links.":"."),
      found:n=>n===1?"1 Treffer":n+" Treffer", error:"Der Inhalt konnte nicht geladen werden. Prüfe die Verbindung und versuch es noch einmal.", retry:"Erneut laden",
      labels:{index:"Übersicht","user-handbuch":"Benutzer-Handbuch","admin-handbuch":"Admin-Handbuch","ki-funktionen":"KI-Funktionen",schnittstellen:"Schnittstellen",glossar:"Glossar"} },
    en: { help:"Help", skip:"Skip to content", menu:"Table of contents", close:"Close", top:"Back to top",
      search:"Search all manuals", nav:"Manuals", crumbs:"Breadcrumb", pager:"More chapters", prev:"Previous chapter", next:"Next chapter",
      guide:"How it works", toApp:"To the board", toSite:"dispatcher-ai.de", version:v=>"As of version "+v,
      loading:"Loading …", copy:"Copy", copied:"Copied", zoom:a=>"Enlarge "+a, term:"Term",
      none:s=>"Nothing found for “"+s+"”. Try a shorter or different term"+(IN_APP?" or ask the help assistant at the bottom left.":"."),
      found:n=>n===1?"1 result":n+" results", error:"The content could not be loaded. Check your connection and try again.", retry:"Reload",
      labels:{index:"Overview","user-handbuch":"User manual","admin-handbuch":"Admin manual","ki-funktionen":"AI features",schnittstellen:"Interfaces",glossar:"Glossary"} }
  };
  const u = () => UI[HLANG];

  // ── Symbole: Zeichnungen aus ICONS in static/core.js (maßgeblich), hier kopiert, weil die
  //    Seite auch ohne App ausgeliefert wird ────────────────────────────────────────────────
  const ICONS = {
    bot: '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2M20 14h2M15 13v2M9 13v2"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6M14 11v6"/>',
    pencil: '<path d="M17 3a2.83 2.83 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/>',
    warning: '<path d="M10.3 4.3 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
    pin: '<path d="M12 17v5"/><path d="M9 10.8a2 2 0 0 1-1.1 1.8l-1.8.9A2 2 0 0 0 5 15.2V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.8a2 2 0 0 0-1.1-1.7l-1.8-.9A2 2 0 0 1 15 10.8V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>',
    hourglass: '<path d="M5 2h14M5 22h14"/><path d="M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4a2 2 0 0 0-.6 1.4V22"/><path d="M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4a2 2 0 0 0 .6-1.4V2"/>',
    bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
    folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9L9.6 3.9A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',
    branch: '<path d="M6 3v12"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>',
    checkCheck: '<path d="M18 6 7 17l-5-5"/><path d="m22 10-7.5 7.5L13 16"/>',
    refresh: '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    lock: '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8M12 17v4"/>',
    globe: '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    building: '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
    tag: '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42Z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    flag: '<path d="M4 22V4"/><path d="M4 4h13l-2 4 2 4H4"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    copy: '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    fileText: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    help: '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
    up: '<path d="m6 15 6-6 6 6"/>', external: '<path d="M7 17 17 7M8 7h9v9"/>'
  };
  const icon = (n, label) => '<svg class="ic" viewBox="0 0 24 24" '+(label?'role="img" aria-label="'+label+'"':'aria-hidden="true"')+'>'+ICONS[n]+"</svg>";
  // Emoji/Zeichen der Handbücher → Symbol, das auch die App zeigt. Mit Beschriftung, wo das
  // Zeichen allein steht und sonst nichts vorgelesen würde.
  const GLYPHS = { "🔔":"bell","☰":["menu","Menü","Menu"],"📌":"pin","⏳":"hourglass","⏱":"clock","📁":"folder","🗑":"trash","✉":"mail","📧":"mail",
    "🤖":"bot","⚠":"warning","🚨":"warning","🔄":"refresh","✔":"checkCheck","✅":"check","✓":["check","Häkchen","check mark"],"⚑":"flag","🏁":"flag",
    "⑂":"branch","🌐":"globe","☀":"sun","🌙":"moon","🖥":"monitor","🏢":"building","🏷":"tag","👥":"users","📋":"fileText","🔒":"lock",
    "⬇":"download","✕":["x","X","X"],"✎":"pencil","➕":"plus" };
  const DOTS = { "🟢":"g","🟡":"y","🔴":"r" };
  const GLYPH_RE = new RegExp("("+Object.keys(GLYPHS).concat(Object.keys(DOTS)).join("|")+")\\uFE0F?","gu");
  const glyphs = html => html.replace(GLYPH_RE, (m,c) => {
    if(DOTS[c]) return '<span class="dot dot-'+DOTS[c]+'"></span>';
    const g = GLYPHS[c]; return Array.isArray(g) ? icon(g[0], HLANG==="de"?g[1]:g[2]) : icon(g);
  });

  // ── Markdown ───────────────────────────────────────────────────────────────────────────────
  const esc = s => s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
  // GitHub-Anker, identisch zu helpkb.slug: Wiederholungen je Dokument werden nummeriert (x, x-1 …)
  function slug(s, seen){
    const b = s.toLowerCase().replace(/[^\p{L}\p{N}\s-]/gu,"").trim().replace(/\s/g,"-");
    if(!seen) return b;
    const n = seen[b] || 0; seen[b] = n + 1;
    return n ? b+"-"+n : b;
  }
  const KEY = "Strg|Ctrl|Cmd|Alt|Umschalt|Shift|Esc|Enter|Entf|Del|Tab|F\\d{1,2}|⌘|[←→↑↓?K]";
  const KEYS_RE = new RegExp("^(?:"+KEY+")(?:\\s*[+/]\\s*(?:"+KEY+"))*$");
  const code = c => KEYS_RE.test(c)
    ? c.split(/(\s*[+/]\s*)/).map((p,i)=> i%2 ? " "+p.trim()+" " : "<kbd>"+esc(p)+"</kbd>").join("")
    : "<code>"+esc(c)+"</code>";
  function link(text, href, doc){
    if(/^https?:\/\//i.test(href)) return '<a href="'+href+'" target="_blank" rel="noopener">'+text+"</a>";
    if(/^guide\.html/i.test(href)) return '<a href="'+guideHref()+href.slice(10)+'" target="_blank" rel="noopener">'+text+"</a>";
    if(href[0]==="#") return '<a href="#'+doc+"/"+href.slice(1)+'">'+text+"</a>";
    const m = href.match(/^([a-z0-9-]+)(?:\.en)?\.md(?:#(.+))?$/i);      // auch user-handbuch.en.md#…
    return '<a href="'+(m ? "#"+m[1]+(m[2]?"/"+m[2]:"") : href)+'">'+text+"</a>";
  }
  function inline(t, doc){
    const keep = [], hold = h => "\u0001"+(keep.push(h)-1)+"\u0001";
    t = t.replace(/`([^`]+)`/g, (m,c)=>hold(code(c)));
    t = t.replace(/\\([\\`*_{}\[\]()#+.!|>~-])/g, (m,c)=>hold(esc(c)));
    t = esc(t);
    t = t.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m,x,h)=>link(x,h,doc));
    t = t.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>").replace(/\*([^*\n]+)\*/g,"<em>$1</em>")
         .replace(/(^|[^\w])_([^_]+)_(?!\w)/g,"$1<em>$2</em>");
    return glyphs(t).replace(/\u0001(\d+)\u0001/g, (m,i)=>keep[i]);
  }
  const plain = s => s.replace(/!\[[^\]]*\]\([^)]*\)/g,"").replace(/\[([^\]]+)\]\([^)]*\)/g,"$1").replace(/\*\*|`/g,"")
    .replace(/(^|[^\p{L}\p{N}])[*_]([^*_]+)[*_]/gu,"$1$2").replace(/\\(.)/g,"$1").replace(GLYPH_RE,"").replace(/\s+/g," ").trim();
  const TERM = /^(\*\*.+?\*\*[^—]*?)\s+—\s+(.*)$/;
  const termId = s => "begriff-"+slug(plain(s.match(/^\*\*(.+?)\*\*/)[1]));
  function list(items, doc){
    if(doc==="glossar" && items.every(x=>!x.indent && TERM.test(x.text)))
      return '<dl class="terms">'+items.map(x=>{ const m=x.text.match(TERM);
        return '<div id="'+termId(x.text)+'"><dt>'+inline(m[1],doc)+"</dt><dd>"+inline(m[2],doc)+"</dd></div>"; }).join("")+"</dl>";
    if(doc==="index" && items.every(x=>/^\[[^\]]+\]\([^)]+\) — /.test(x.text)))
      return '<ul class="links">'+items.map(x=>{ const i=x.text.indexOf(" — ");
        return "<li>"+inline(x.text.slice(0,i),doc)+"<span>"+inline(x.text.slice(i+3),doc)+"</span></li>"; }).join("")+"</ul>";
    const o = items[0].ordered;
    let h = o ? (items[0].num>1 ? '<ol start="'+items[0].num+'">' : "<ol>") : "<ul>", i=0;
    while(i<items.length){
      let j=i+1; while(j<items.length && items[j].indent>items[i].indent) j++;
      h += "<li>"+inline(items[i].text,doc)+(j>i+1?list(items.slice(i+1,j),doc):"")+"</li>"; i=j;
    }
    return h+(o?"</ol>":"</ul>");
  }
  const LI = /^(\s*)([-*+]|\d+\.)\s+(.*)$/;
  const isSep = l => /^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$/.test(l);
  const cells = r => r.trim().replace(/^\|/,"").replace(/\|$/,"").split("|").map(c=>c.trim());
  /* lines → HTML. up = 1 hebt Überschriften eine Stufe an (Kapitelseite: ## wird h1). */
  function render(lines, doc, seen, up){
    let out="", i=0, para=[];
    const flush = () => { if(para.length){ out+="<p>"+inline(para.join(" "),doc)+"</p>"; para=[]; } };
    while(i<lines.length){
      const line = lines[i]; let m;
      if(!line.trim() || /^\s*<!--.*-->\s*$/.test(line)){ flush(); i++; continue; }
      if(/^\s*```/.test(line)){ flush(); const buf=[]; i++;
        while(i<lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
        i++; out+='<div class="pre"><pre tabindex="0"><code>'+esc(buf.join("\n"))+"</code></pre></div>"; continue; }
      if((m=line.match(/^(#{1,6})\s+(.*)$/))){ flush(); const t=m[2].trim(), l=Math.max(1,m[1].length-up);
        out+="<h"+l+' id="'+esc(slug(t,seen))+'">'+inline(t,doc)+"</h"+l+">"; i++; continue; }
      if(/^-{3,}$/.test(line.trim())){ flush(); i++; continue; }          // Trennlinien: Abstand genügt
      if((m=line.trim().match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/))){ flush(); const a=esc(m[1].replace(/^Screenshot:\s*/,""));
        out+='<figure hidden><button type="button" class="shot" aria-label="'+u().zoom(a)+'"><img src="'+m[2]+'" alt="'+a+'"></button><figcaption>'+a+"</figcaption></figure>"; i++; continue; }
      if(line.trim()[0]==="|" && isSep(lines[i+1]||"")){ flush();
        const head=cells(line).map(c=>inline(c,doc)), names=cells(line).map(c=>esc(plain(c))); i+=2;
        out+='<div class="table-wrap"><table class="cols-'+head.length+'"><thead><tr>'+head.map(c=>'<th scope="col">'+c+"</th>").join("")+"</tr></thead><tbody>";
        while(i<lines.length && lines[i].trim()[0]==="|")
          out+="<tr>"+cells(lines[i++]).map((c,n)=>'<td data-label="'+(names[n]||"")+'">'+inline(c,doc)+"</td>").join("")+"</tr>";
        out+="</tbody></table></div>"; continue; }
      if(/^>\s?/.test(line)){ flush(); const buf=[];
        while(i<lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/,""));
        const t=buf.join(" "), w=/^\s*⚠/.test(t);
        out+='<div class="note'+(w?" warn":"")+'">'+icon(w?"warning":"info")+"<p>"+inline(t.replace(/^\s*⚠\uFE0F?\s*/,""),doc)+"</p></div>"; continue; }
      if(LI.test(line)){ flush(); const items=[];
        while(i<lines.length && (m=lines[i].match(LI))){ items.push({indent:m[1].length,ordered:/\d/.test(m[2]),num:parseInt(m[2],10),text:m[3]}); i++; }
        out+=list(items,doc); continue; }
      para.push(line.trim()); i++;
    }
    flush();
    return out;
  }

  // ── Handbücher laden und in Kapitel zerlegen ────────────────────────────────────────────────
  const label = raw => { const t=plain(raw), m=t.match(/^(\d+[a-z]?)\.\s+(.*)$/); return m ? {num:m[1],title:m[2]} : {num:"",title:t}; };
  function parse(md, doc){
    const d = {doc, intro:[], chapters:[], heads:[]}, seen = {}; let cur=null, sec=null, fence=false;
    md.replace(/\r\n?/g,"\n").split("\n").forEach(line=>{
      if(/^\s*```/.test(line)) fence=!fence;
      const m = !fence && line.match(/^(#{1,6})\s+(.*)$/);
      if(m){
        const before = {...seen}, id = slug(m[2].trim(), seen), l = m[1].length;
        if(l===2 || (l===3 && cur)) d.heads.push(id);
        if(l===2){ cur = {id, ...label(m[2]), lines:[], subs:[], ids:[id], seen:before}; sec = {id, text:[]}; cur.own=sec; d.chapters.push(cur); }
        else if(cur){ cur.ids.push(id); if(l===3){ sec = {id, title:plain(m[2]), text:[]}; cur.subs.push(sec); } }
      } else if(sec) sec.text.push(line);
      (cur ? cur.lines : d.intro).push(line);
    });
    return d;
  }
  const docs = {};                              // "de:user-handbuch" → Promise<Dokument>
  function load(id, lang){
    const key = lang+":"+id;
    return docs[key] || (docs[key] = fetch(id+(lang==="en"?".en":"")+".md",{cache:"no-cache"})
      .then(r=>{ if(!r.ok) throw new Error(r.status); return r.text(); }).then(t=>parse(t,id))
      .catch(e=>{ delete docs[key]; throw e; }));
  }
  // Umbenannte Überschriften (alte Links): Admin-Handbuch, Issue #27
  const ALIASES = {"datenimport":"aufgaben-importieren-excelcsv","data-import":"import-tasks-excelcsv","5-ki-einstellungen":"7-ki-einstellungen","6-ki-skills-prompts":"8-ki-skills-prompts","6a-ki-agenten":"8a-ki-agenten","7-projektvorlagen":"karte-projektvorlagen","8-schnittstellen":"9-schnittstellen","9-api-doku":"10-api-doku","10-auswertung":"12-auswertung","11-datensicherung--datenbank":"13-datensicherung--datenbank","12-system":"11-erscheinungsbild","karte-zeiterfassung--budgetprüfung":"karte-budgetregeln","leistungsarten-abwesenheitsarten-personentag":"karte-leistungsarten--zeiten","5-ai-settings":"7-ai-settings","6-ai-skills-prompts":"8-ai-skills-prompts","6a-ai-agent":"8a-ai-agent","7-project-templates":"project-templates-card","8-integrations":"9-integrations","9-api-docs":"10-api-docs","10-reports":"12-reports","11-backup--database":"13-backup--database","time-tracking--budget-check-card":"budget-rules-card","activity-types-absence-types-person-day":"activity-types--time-card"};
  function resolve(d, a){
    if(!a) return null;
    const all = d.chapters.flatMap(c=>c.ids);
    return [a, ALIASES[a], a==="12-system" ? "11-appearance" : null].find(x=>x && all.includes(x)) || (a.startsWith("begriff-") ? a : null);
  }
  const href = (doc, id) => "#"+doc+(id ? "/"+id : "");
  function parseHash(){
    let h = location.hash.slice(1); try { h = decodeURIComponent(h); } catch(e){}
    const i = h.indexOf("/"), id = i<0 ? h : h.slice(0,i);
    return DOC_IDS.includes(id) ? {id, anchor: i<0 ? null : h.slice(i+1)} : {id:"index", anchor:null};
  }

  // ── Bausteine der Seite ─────────────────────────────────────────────────────────────────────
  const chapLink = (doc, c, cls) => '<a class="'+cls+'" href="'+esc(href(doc,c.id))+'">'+(c.num?'<span class="n">'+c.num+"</span>":"")+"<span>"+esc(c.title)+"</span></a>";
  const directory = d => '<div class="dir">'+d.chapters.map(c=>"<section>"+chapLink(d.doc,c,"ch")+
    (c.subs.length ? "<ul>"+c.subs.map(s=>'<li><a href="'+esc(href(d.doc,s.id))+'">'+esc(s.title)+"</a></li>").join("")+"</ul>" : "")+"</section>").join("")+"</div>";
  // Das handgepflegte Inhaltsverzeichnis am Anfang ersetzt die Kapitelübersicht
  function withoutToc(lines){
    const isToc = l => /^\s*(\d+\.|-)\s+\[[^\]]+\]\(#/.test(l);
    const first = lines.findIndex(isToc);
    return lines.filter((l,i)=>!isToc(l) && !(i===first-1 && /^\*\*[^*]+\*\*$/.test(l.trim())));
  }

  let shown = {}, run = 0, version = "";
  function renderSide(){
    const {id, d, chap} = shown;
    side.setAttribute("aria-label", u().nav);
    side.innerHTML = "<ul>"+DOC_IDS.map(x=>{
      const open = x===id && x!=="index" && d;
      return '<li><a class="doc" href="#'+x+'"'+(x===id && !chap ? ' aria-current="page"' : "")+">"+u().labels[x]+"</a>"+(open ? '<ul class="chaps">'+d.chapters.map(c=>
        "<li>"+chapLink(x,c,"chap").replace("<a ", c===chap ? '<a aria-current="page" ' : "<a ")+(c===chap && c.subs.length ? '<ul class="subs">'+c.subs.map(s=>
          '<li><a data-sub="'+esc(s.id)+'" href="'+esc(href(x,s.id))+'">'+esc(s.title)+"</a></li>").join("")+"</ul>" : "")+"</li>").join("")+"</ul>" : "")+"</li>";
    }).join("")+'</ul><div class="more"><a href="'+guideHref()+'" target="_blank" rel="noopener">'+u().guide+icon("external")+"</a>"+
      (version ? '<p class="ver">'+esc(u().version(version))+"</p>" : "")+"</div>";
    reveal(side.querySelector('.chaps [aria-current]'));
  }
  function reveal(a){                            // Eintrag in der Leiste sichtbar halten, ohne die Seite zu rollen
    if(!a) return;
    const r=a.getBoundingClientRect(), s=side.getBoundingClientRect();
    if(r.top<s.top+8 || r.bottom>s.bottom-96) side.scrollTop += r.top-s.top-s.height/3;
  }
  let spyWait = false;
  function spy(){
    spyWait = false;
    $("backtop").hidden = scrollY<600;
    const subs = [...side.querySelectorAll("[data-sub]")]; if(!subs.length) return;
    const line = $("home").parentNode.offsetHeight+40; let cur=null;
    subs.forEach(a=>{ const h=document.getElementById(a.dataset.sub); if(h && h.getBoundingClientRect().top<=line) cur=a; });
    if(cur && innerHeight+scrollY>=document.documentElement.scrollHeight-2){          // Seitenende: letzter Abschnitt im Bild
      const t = parseHash().anchor, hit = subs.find(a=>a.dataset.sub===t); if(hit) cur=hit; }
    if(cur && cur.hasAttribute("aria-current")) return;
    subs.forEach(a=>a.removeAttribute("aria-current"));
    if(cur){ cur.setAttribute("aria-current","location"); reveal(cur); }
  }
  addEventListener("scroll", ()=>{ if(!spyWait){ spyWait=true; requestAnimationFrame(spy); } }, {passive:true});

  // Fehlende Screenshots bleiben unsichtbar (figure[hidden]); die übrigen erscheinen nach dem Laden.
  function showImages(){
    return Promise.race([new Promise(r=>setTimeout(r,1500)), Promise.all([...content.querySelectorAll("figure img")].map(img=>new Promise(done=>{
      const ok = () => { img.closest("figure").hidden = false; done(); };
      if(img.complete && img.naturalWidth) return ok();
      img.addEventListener("load", ok); img.addEventListener("error", done);
    })))]);
  }
  function jump(a){
    const el = a && document.getElementById(a);
    if(!el){ scrollTo(0,0); return; }
    el.scrollIntoView({block:"start"});
    el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
  }

  async function route(ev){
    const my = ++run, {id, anchor} = parseHash(), lang = HLANG;
    closeSide(); closeHits();
    const slow = setTimeout(()=>{ if(my===run) content.innerHTML='<p class="loading">'+u().loading+"</p>"; }, 400);
    let d, all = [];
    try { d = await load(id, lang); if(id==="index") all = await Promise.all(MANUALS.map(x=>load(x,lang))); }
    catch(e){
      clearTimeout(slow); if(my!==run) return;
      shown = {id}; renderSide();
      content.innerHTML = "<p>"+u().error+'</p><button type="button" class="retry" id="retry">'+u().retry+"</button>";
      $("retry").addEventListener("click", ()=>route()); return;
    }
    clearTimeout(slow); if(my!==run) return;
    const target = resolve(d, anchor), one = ONE_PAGE.includes(id);
    const chap = one ? null : d.chapters.find(c=>c.ids.includes(target)) || null;
    if(shown.id===id && shown.chap===chap && shown.lang===lang && shown.d===d && content.querySelector("h1")){ jump(chap && target===chap.id ? null : target); return; }

    shown = {id, d, chap, lang};
    const name = u().labels[id];
    let html = "";
    if(id!=="index") html += '<nav class="crumbs" aria-label="'+u().crumbs+'"><a href="#index">'+u().help+"</a><span aria-hidden=\"true\">/</span>"+
      (chap ? '<a href="#'+id+'">'+name+"</a>" : "<span>"+name+"</span>")+"</nav>";
    if(chap){
      html += render(chap.lines, id, {...chap.seen}, 1);
      const i = d.chapters.indexOf(chap), p = d.chapters[i-1], n = d.chapters[i+1];
      html += '<nav class="pager" aria-label="'+u().pager+'">'+(p?'<a class="prev" href="'+esc(href(id,p.id))+'"><span>'+u().prev+"</span>"+esc(p.title)+"</a>":"")+
        (n?'<a class="next" href="'+esc(href(id,n.id))+'"><span>'+u().next+"</span>"+esc(n.title)+"</a>":"")+"</nav>";
    } else if(one){
      const seen = {}; html += render(d.intro, id, seen, 0)+d.chapters.map(c=>render(c.lines,id,{...c.seen},0)).join("");
    } else html += render(withoutToc(d.intro), id, {}, 0)+directory(d);
    content.className = "content doc-"+id;
    content.innerHTML = html;
    if(id==="index") content.querySelectorAll("h3 > a").forEach(a=>{       // „Alle Funktionen“: Kapitel je Handbuch
      const m = all.find(x=>a.getAttribute("href")==="#"+x.doc), p = a.parentNode.nextElementSibling;
      if(m) (p && p.tagName==="P" ? p : a.parentNode).insertAdjacentHTML("afterend", directory(m)); });
    if(navigator.clipboard) content.querySelectorAll(".pre").forEach(p=>{
      const b = document.createElement("button"); b.type="button"; b.innerHTML = icon("copy")+"<span>"+u().copy+"</span>";
      b.addEventListener("click", ()=>navigator.clipboard.writeText(p.querySelector("code").textContent).then(()=>{
        b.lastChild.textContent = u().copied; $("status").textContent = u().copied; setTimeout(()=>{ b.lastChild.textContent = u().copy; }, 2000); }).catch(()=>{}));
      p.prepend(b); });
    document.title = (chap ? chap.title+" · " : "")+(id==="index" ? u().help : name)+" · Plan and Dispatch AI";
    renderSide();
    const go = chap && target===chap.id ? null : target;
    jump(go);
    if(ev) content.focus({preventScroll:true});
    const y = scrollY; await showImages();
    if(my===run && go && Math.abs(scrollY-y)<2) jump(go);     // Bilder darüber haben den Abschnitt verschoben
    if(my===run) spy();
  }
  addEventListener("hashchange", route);
  content.addEventListener("click", e=>{                      // Klick auf die schon aktive Adresse: trotzdem springen
    const a = e.target.closest('a[href^="#"]');
    if(a && a.hash===location.hash){ e.preventDefault(); route(); }
    const s = e.target.closest(".shot"); if(!s) return;
    const img = s.querySelector("img"), z = $("zoom");
    z.setAttribute("aria-label", img.alt);
    z.innerHTML = '<button type="button" aria-label="'+u().close+'">'+icon("x")+"</button>"; z.prepend(img.cloneNode()); z.showModal();
  });
  side.addEventListener("click", e=>{ const a=e.target.closest('a[href^="#"]'); if(a && a.hash===location.hash){ e.preventDefault(); route(); } });
  $("zoom").addEventListener("click", ()=>$("zoom").close());
  $("skip").addEventListener("click", e=>{ e.preventDefault(); content.focus(); });   // #content wäre für den Router eine Seite

  // ── Suche über alle Handbücher ──────────────────────────────────────────────────────────────
  // Faltung zeichenweise, damit Fundstellen im Originaltext dieselbe Position haben
  const fold = s => s.replace(/[^\x00-\x7f]/g, c=>c.normalize("NFD")[0]).toLowerCase();
  const index = {};
  function buildIndex(lang){
    return index[lang] || (index[lang] = Promise.all(MANUALS.map(x=>load(x,lang))).then(ds=>{
      const out = [];
      const add = (d, path, title, id, lines) => {
        const text = plain(lines.filter(l=>!/^\s*(<!--|```|!\[|\|?[\s:|-]+$)/.test(l)).map(l=>l.replace(/☰/g,lang==="de"?"Menü":"Menu").replace(/^\s*(>|[-*+]|\d+\.)\s+/,"").replace(/\s*\|\s*/g," · ").replace(/^ · | · $/g,"")).join(" "));
        out.push({doc:d.doc, path, title, id, text, ft:fold(title), fx:fold(text), fp:fold(path)});
      };
      ds.forEach(d=>d.chapters.forEach(c=>{
        if(d.doc==="glossar"){ c.own.text.forEach(l=>{ const m=l.match(/^[-*+]\s+(.*)$/), t=m && m[1].match(TERM);
          if(t) add(d, UI[lang].labels.glossar+" › "+UI[lang].term, plain(t[1]), termId(m[1]), [t[2]]); }); return; }
        const base = UI[lang].labels[d.doc];
        add(d, base, c.title, c.id, c.own.text);
        c.subs.forEach(s=>add(d, base+" › "+c.title, s.title, s.id, s.text));
      }));
      return out;
    }).catch(e=>{ delete index[lang]; throw e; }));
  }
  function find(idx, query){
    const terms = fold(query).split(/\s+/).filter(Boolean), phrase = terms.join(" ");
    const score = all => idx.map(s=>{
      let v=0, n=0;
      terms.forEach(t=>{
        const h=s.ft.indexOf(t), x=s.fx.split(t).length-1, p=s.fp.includes(t);
        if(h<0 && !x && !p) return; n++;
        if(h>=0) v += h===0 || /[^a-z0-9]/.test(s.ft[h-1]) ? 24 : 14;
        v += Math.min(x,6)*1.5+(p?3:0);
      });
      if(!n || (all && n<terms.length)) return null;
      if(s.ft===phrase) v+=40; else if(terms.length>1 && s.ft.includes(phrase)) v+=20;
      if(terms.length>1 && s.fx.includes(phrase)) v+=10;
      return {s, v:v*n/terms.length};
    }).filter(Boolean).sort((a,b)=>b.v-a.v);
    const r = score(true);
    return {terms, list:(r.length ? r : terms.length>1 ? score(false) : []).map(x=>x.s)};
  }
  function marked(text, terms){
    const f = fold(text); let spans=[];
    terms.forEach(t=>{ for(let i=f.indexOf(t); i>=0; i=f.indexOf(t,i+t.length)) spans.push([i,i+t.length]); });
    spans.sort((a,b)=>a[0]-b[0]); let out="", pos=0;
    spans.forEach(([a,b])=>{ if(a<pos) return; out+=esc(text.slice(pos,a))+"<mark>"+esc(text.slice(a,b))+"</mark>"; pos=b; });
    return out+esc(text.slice(pos));
  }
  function snippet(s, terms){
    const at = Math.min(...terms.map(t=>{ const i=s.fx.indexOf(t); return i<0 ? Infinity : i; }));
    const from = at===Infinity || at<60 ? 0 : s.text.indexOf(" ", at-50)+1;
    let cut = s.text.slice(from, from+150); if(from+150<s.text.length) cut = cut.replace(/\s\S*$/,"")+" …";
    return (from?"… ":"")+marked(cut, terms);
  }
  let sel = -1, asked = 0;
  function closeHits(){ asked++; hits.hidden=true; hits.innerHTML=""; sel=-1; q.setAttribute("aria-expanded","false"); q.removeAttribute("aria-activedescendant"); }
  function select(n){
    const a = [...hits.querySelectorAll("a")]; if(!a.length) return;
    sel = (n+a.length)%a.length;
    a.forEach((x,i)=>x.setAttribute("aria-selected", String(i===sel)));
    a[sel].scrollIntoView({block:"nearest"}); q.setAttribute("aria-activedescendant", a[sel].id);
  }
  async function search(){
    const text = q.value.trim(), my = ++asked;
    if(text.length<2){ closeHits(); return; }
    let idx;
    try { idx = await buildIndex(HLANG); }
    catch(e){ if(my===asked){ hits.innerHTML="<p>"+u().error+"</p>"; hits.hidden=false; } return; }
    if(my!==asked) return;
    const r = find(idx, text), top = r.list.slice(0,12);
    hits.innerHTML = top.length ? top.map((s,i)=>'<a role="option" tabindex="-1" id="hit-'+i+'" href="'+esc(href(s.doc,s.id))+'"><b>'+marked(s.title,r.terms)+'</b><span class="path">'+esc(s.path)+"</span>"+
      (s.text?'<span class="snip">'+snippet(s,r.terms)+"</span>":"")+"</a>").join("") : "<p>"+esc(u().none(text))+"</p>";
    hits.hidden = false; hits.scrollTop = 0; q.setAttribute("aria-expanded","true");
    $("status").textContent = top.length ? u().found(r.list.length) : u().none(text);
    if(top.length) select(0);
  }
  q.addEventListener("focus", ()=>{ buildIndex(HLANG).catch(()=>{}); if(q.value) search(); });
  q.addEventListener("input", search);
  q.addEventListener("keydown", e=>{
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){ e.preventDefault(); select(sel+(e.key==="ArrowDown"?1:-1)); }
    else if(e.key==="Enter"){ const a=hits.querySelectorAll("a")[sel]; if(a){ e.preventDefault(); a.click(); } }
    else if(e.key==="Escape"){ e.preventDefault(); if(hits.hidden){ q.value=""; q.blur(); } else closeHits(); }
  });
  hits.addEventListener("mousemove", e=>{ const a=e.target.closest("a"); if(a && a.getAttribute("aria-selected")!=="true") select([...hits.children].indexOf(a)); });
  hits.addEventListener("click", e=>{ const a=e.target.closest("a"); if(!a || e.metaKey || e.ctrlKey) return;
    q.blur(); if(a.hash===location.hash){ e.preventDefault(); route(); } closeHits(); });
  document.addEventListener("pointerdown", e=>{ if(!e.target.closest("#search")) closeHits(); });
  $("search").addEventListener("focusout", e=>{ if(e.relatedTarget && !$("search").contains(e.relatedTarget)) closeHits(); });

  // ── Leiste (schmale Fenster), Tastatur, Sprache ─────────────────────────────────────────────
  function closeSide(focus){
    if(!side.classList.contains("open")) return;
    side.classList.remove("open"); scrim.classList.remove("show"); burger.setAttribute("aria-expanded","false"); if(focus===true) burger.focus();
  }
  burger.addEventListener("click", ()=>{ side.classList.add("open"); scrim.classList.add("show"); burger.setAttribute("aria-expanded","true");
    const a = side.querySelector("[aria-current]")||side.querySelector("a"); a.focus(); });
  scrim.addEventListener("click", ()=>closeSide(true));
  side.addEventListener("focusout", e=>{ if(e.relatedTarget && !side.contains(e.relatedTarget)) closeSide(); });
  document.addEventListener("keydown", e=>{
    if(e.key==="Escape") closeSide(true);
    if(e.key==="/" && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest("input,textarea,select,[contenteditable]") && !$("zoom").open){ e.preventDefault(); q.focus(); q.select(); }
  });
  $("backtop").addEventListener("click", ()=>{ scrollTo(0,0); content.focus({preventScroll:true}); });

  function renderChrome(){
    document.documentElement.lang = HLANG;
    $("h-sub").textContent = u().help; $("skip").textContent = u().skip;
    burger.innerHTML = icon("menu"); burger.setAttribute("aria-label", u().menu);
    $("backtop").innerHTML = icon("up"); $("backtop").setAttribute("aria-label", u().top); $("backtop").title = u().top;
    q.placeholder = u().search; q.setAttribute("aria-label", u().search); hits.setAttribute("aria-label", u().search);
    const app = $("app-link"); app.textContent = IN_APP ? u().toApp : u().toSite; if(IN_APP) app.href = "/";
    document.querySelectorAll(".langtoggle button").forEach(b=>b.setAttribute("aria-pressed", String(b.dataset.lang===HLANG)));
  }
  // Sprachwechsel bleibt im selben Abschnitt: DE und EN sind gleich gegliedert (check_help.py),
  // die Überschriften werden über ihre Position zugeordnet.
  setHelpLang = async function(l){
    if(!HELP_LANGS.includes(l) || l===HLANG) return;
    const {id, anchor} = parseHash(), from = HLANG; let to = null;
    HLANG = l;
    if(typeof LANG !== "undefined") LANG = HLANG;            // Hilfe-Assistent (i18n.js)
    try { keepLang(l); } catch(e){}
    renderChrome(); closeHits();
    if(anchor) try {
      const [a,b] = await Promise.all([load(id,from),load(id,l)]), i = a.heads.indexOf(resolve(a,anchor)); to = b.heads[i] || null;
    } catch(e){}
    const now = parseHash();
    if(HLANG!==l || now.id!==id || now.anchor!==anchor) return;      // inzwischen weitergeklickt
    history.replaceState(null, "", "?lang="+l+href(id,to)); route();
  };
  document.querySelectorAll(".langtoggle button").forEach(b=>b.addEventListener("click", ()=>setHelpLang(b.dataset.lang)));

  fetch("HELP_STATE.json").then(r=>r.ok?r.json():null).then(s=>{ if(s && s.version){ version=String(s.version); if(shown.id) renderSide(); } }).catch(()=>{});
  if("scrollRestoration" in history) history.scrollRestoration = "manual";
  renderChrome();
  route();
})();
