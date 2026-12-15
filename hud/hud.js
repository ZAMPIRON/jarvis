// HUD do Jarvis: lê /estado a cada segundo e atualiza a tela.
// Regra de segurança: texto vindo de e-mails, agenda ou música entra só por textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const CORES = { verde: "#34D399", ambar: "#F59E0B", vermelho: "#F87171", apagado: "#8FA3B5", acento: "#22D3EE" };
const TEXTO_ORBE = { aguardando: "AGUARDANDO", ouvindo: "OUVINDO…", pensando: "PENSANDO…",
                     falando: "FALANDO", desligado: "JARVIS DESLIGADO" };

function el(tag, estilo, texto) {
  const e = document.createElement(tag);
  if (estilo) e.style.cssText = estilo;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function trocar(container, filhos) {
  container.replaceChildren(...filhos);
}

// Tela sempre inteira, em qualquer resolução (desenhada em 1366×768)
function ajustarEscala() {
  const s = Math.min(innerWidth / 1366, innerHeight / 768);
  $("tela").style.transform = `translate(-50%, -50%) scale(${s})`;
}
addEventListener("resize", ajustarEscala);
ajustarEscala();

function relogio() {
  const agora = new Date();
  $("hora").textContent = agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  $("data").textContent = agora.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
}
setInterval(relogio, 1000);
relogio();

function bolinha(id, cor) { $(id).style.background = cor; }

function categoriaClima(c) {
  if (c >= 95) return "trovoada";
  if (c >= 51) return "chuva";
  if (c === 45 || c === 48) return "neblina";
  if (c >= 2) return "nuvem";
  return "sol";
}

function mostrarClima(c) {
  if (!c) return;
  $("temp").textContent = `${c.temp}°`;
  $("clima-texto").textContent = c.texto;
  $("c-min").textContent = `Mín ${c.min}°`;
  $("c-max").textContent = `Máx ${c.max}°`;
  $("c-chuva").textContent = `Chuva ${c.chuva}%`;
  $("c-umidade").textContent = `Umidade ${c.umidade}%`;
  const cat = categoriaClima(c.codigo);
  // Em SVG a propriedade .hidden não funciona: esconde pelo estilo
  document.querySelectorAll("#icone-clima g").forEach((g) => {
    g.style.display = g.dataset.clima === cat ? "" : "none";
  });
}

function mostrarAgenda(lista, erro) {
  if (!lista) { trocar($("agenda"), [el("div", "", erro ? "Google desconectado." : "carregando…")]); $("agenda").firstChild.className = "vazio"; return; }
  if (!lista.length) { const v = el("div", "", "Nada na agenda hoje."); v.className = "vazio"; trocar($("agenda"), [v]); return; }
  const agora = Date.now();
  const proximo = lista.findIndex((ev) => ev.inicio && new Date(ev.inicio).getTime() > agora);
  trocar($("agenda"), lista.slice(0, 5).map((ev, i) => {
    const destaque = i === proximo;
    const linha = el("div", `display:flex;gap:14px;align-items:flex-start;padding:7px 12px;border-radius:10px;background:${destaque ? "#0C2530" : "transparent"}`);
    linha.append(el("span", `font-family:'JetBrains Mono',monospace;font-size:14px;min-width:46px;color:${destaque ? CORES.acento : "#C9D6E2"}`, ev.hora));
    const caixa = el("div", "min-width:0");
    caixa.append(el("div", "font-size:14px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis", ev.titulo));
    let detalhe = ev.local || "";
    if (destaque) {
      const min = Math.round((new Date(ev.inicio).getTime() - agora) / 60000);
      if (min <= 120) detalhe = `em ${min} minuto${min === 1 ? "" : "s"}` + (ev.local ? ` · ${ev.local}` : "");
    }
    if (detalhe) caixa.append(el("div", "font-size:12px;color:#8FA3B5;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis", detalhe));
    linha.append(caixa);
    return linha;
  }));
}

function mostrarEmails(emails, erro) {
  if (!emails) {
    $("emails-total").textContent = "";
    const v = el("div", "", erro ? "Google desconectado: rode conectar_google.bat." : "carregando…");
    v.className = "vazio"; trocar($("emails"), [v]); return;
  }
  $("emails-total").textContent = emails.total ? `${emails.total} não lido${emails.total === 1 ? "" : "s"}` : "";
  if (!emails.lista.length) { const v = el("div", "", "Nenhum e-mail novo nas últimas 24 horas."); v.className = "vazio"; trocar($("emails"), [v]); return; }
  trocar($("emails"), emails.lista.map((e) => {
    const item = el("div", "padding-bottom:10px;border-bottom:1px solid #16232F;min-width:0");
    item.append(el("div", `font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:${e.importante ? "#E6EEF5" : "#C9D6E2"}`, e.de));
    item.append(el("div", "font-size:13px;color:#C9D6E2;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis", e.assunto));
    return item;
  }));
}

function mostrarTarefas(lista) {
  $("card-tarefas").hidden = !lista || !lista.length;  // sem tarefa, o espaço fica para os prazos
  if (!lista || !lista.length) return;
  const recentes = lista.slice(-2).reverse();
  trocar($("tarefas"), recentes.map((t) => {
    const cor = { pronta: CORES.verde, falhou: CORES.vermelho, rodando: CORES.acento }[t.estado] || CORES.apagado;
    const item = el("div", "min-width:0");
    const topo = el("div", "display:flex;justify-content:space-between;gap:10px;font-size:13px");
    topo.append(el("span", "white-space:nowrap;overflow:hidden;text-overflow:ellipsis", t.descricao));
    topo.append(el("span", `color:${cor};flex:none`, t.estado));
    const barra = el("div"); barra.className = "barra";
    const enchimento = el("div", t.estado === "rodando" ? "" : `width:${t.estado === "na fila" ? 0 : 100}%;background:${cor}`);
    if (t.estado === "rodando") enchimento.className = "rodando";
    barra.append(enchimento);
    item.append(topo, barra);
    return item;
  }));
}

function quandoPrazo(p) {
  if (p.dias === 0) return "hoje";
  if (p.dias === 1) return "amanhã";
  if (p.dias < 0) return `há ${-p.dias} dia${p.dias === -1 ? "" : "s"}`;
  if (p.dias <= 30) return `em ${p.dias} dias`;
  const [a, m, d] = p.data.split("-");
  return `${d}/${m}`;
}

function mostrarPrazos(pz) {
  $("prazos-atrasados").textContent = pz && pz.atrasados ? `${pz.atrasados} atrasado${pz.atrasados === 1 ? "" : "s"}` : "";
  if (!pz || !pz.lista) {
    const v = el("div", "", pz && pz.erro ? `Ajudante: ${pz.erro}.` : "carregando…"); v.className = "vazio";
    trocar($("prazos"), [v]); return;
  }
  if (!pz.lista.length) { const v = el("div", "", "Nenhum prazo pendente."); v.className = "vazio"; trocar($("prazos"), [v]); return; }
  const itens = pz.lista.map((p) => {
    const perto = p.dias <= 2;
    const cor = p.atrasado ? CORES.vermelho : perto ? CORES.ambar : "#C9D6E2";
    const linha = el("div", `display:flex;gap:10px;align-items:baseline;padding:5px 8px;border-radius:8px;min-width:0;` +
      (p.atrasado ? "background:rgba(248,113,113,.12);border-left:3px solid #F87171" : ""));
    linha.append(el("span", `font-family:'JetBrains Mono',monospace;font-size:12px;min-width:62px;flex:none;color:${cor}`, quandoPrazo(p)));
    const caixa = el("div", "min-width:0");
    caixa.append(el("div", `font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:${p.atrasado ? "#FECACA" : "#E6EEF5"}`,
      (p.uni ? `${p.uni} · ` : "") + p.texto));
    linha.append(caixa);
    return linha;
  });
  if (pz.erro) { const v = el("div", "font-size:11px;color:#F59E0B", `Sem a nuvem do Ajudante: ${pz.erro}.`); itens.unshift(v); }
  trocar($("prazos"), itens);
}

function formatarTokens(n) {
  if (n >= 1e6) return `${(n / 1e6).toFixed(1).replace(".", ",")} mi`;
  if (n >= 1e3) return `${Math.round(n / 1e3)} mil`;
  return String(n);
}

function mostrarUso(u) {
  if (!u) return;
  if (!u.limites.length) {
    const v = el("div", "font-size:12px;color:#8FA3B5", "Limite do Pro: aparece depois da próxima resposta do Claude.");
    trocar($("limites"), [v]);
  } else {
    trocar($("limites"), u.limites.map((l) => {
      const cor = l.alerta ? CORES.vermelho : l.pct >= 60 ? CORES.ambar : CORES.acento;
      const caixa = el("div");
      const topo = el("div", "display:flex;justify-content:space-between;font-size:12px");
      topo.append(el("span", `color:${l.alerta ? CORES.vermelho : "#C9D6E2"}`, `${l.alerta ? "⚠ " : ""}Limite ${l.janela}`));
      topo.append(el("span", `font-family:'JetBrains Mono',monospace;color:${cor}`, `${l.pct}%`));
      const barra = el("div"); barra.className = "barra"; barra.style.marginTop = "3px";
      barra.append(el("div", `width:${Math.min(l.pct, 100)}%;background:${cor}`));
      caixa.append(topo, barra);
      caixa.title = `renova ${l.renova} · lido às ${l.lido}`;
      return caixa;
    }));
  }
  const c = u.claude;
  trocar($("tokens"), [["Hoje", c.hoje], ["Semana", c.semana], ["Mês", c.mes]].map(([nome, s]) => {
    const caixa = el("div", "background:#0E1822;border-radius:8px;padding:5px 8px");
    caixa.append(el("div", "font-size:10px;letter-spacing:.12em;color:#8FA3B5", nome.toUpperCase()));
    caixa.append(el("div", "font-family:'JetBrains Mono',monospace;font-size:12px;margin-top:2px", `${formatarTokens(s.entrada)} entrada`));
    caixa.append(el("div", "font-family:'JetBrains Mono',monospace;font-size:12px", `${formatarTokens(s.saida)} saída`));
    caixa.append(el("div", "font-size:11px;color:#8FA3B5", `${s.pedidos} pedido${s.pedidos === 1 ? "" : "s"}`));
    return caixa;
  }));
}

function corMedidor(rotulo, pct) {
  if (rotulo === "Bateria") return pct <= 20 ? CORES.vermelho : CORES.verde;
  return pct >= 85 ? CORES.vermelho : pct >= 70 ? CORES.ambar : CORES.acento;
}

const SVG = "http://www.w3.org/2000/svg";
function medidor(rotulo, pct) {
  const caixa = el("div", "position:relative;width:64px;height:64px");
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("width", "64"); svg.setAttribute("height", "64"); svg.setAttribute("viewBox", "0 0 76 76");
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${rotulo} ${pct ?? "sem dado"}`);
  const fundo = document.createElementNS(SVG, "circle");
  const arco = document.createElementNS(SVG, "circle");
  for (const c of [fundo, arco]) {
    c.setAttribute("cx", "38"); c.setAttribute("cy", "38"); c.setAttribute("r", "30");
    c.setAttribute("fill", "none"); c.setAttribute("stroke-width", "6");
  }
  fundo.setAttribute("stroke", "#16232F");
  arco.setAttribute("stroke", pct == null ? "#16232F" : corMedidor(rotulo, pct));
  arco.setAttribute("stroke-linecap", "round");
  arco.setAttribute("stroke-dasharray", `${((pct || 0) * 188.5 / 100).toFixed(1)} 188.5`);
  arco.setAttribute("transform", "rotate(-90 38 38)");
  svg.append(fundo, arco);
  const meio = el("div", "position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center");
  meio.append(el("span", "font-family:'JetBrains Mono',monospace;font-size:14px", pct == null ? "—" : `${pct}%`));
  meio.append(el("span", "font-size:10px;color:#8FA3B5", rotulo));
  caixa.append(svg, meio);
  return caixa;
}

function mostrarMaquinas(e) {
  const n = e.notebook || {};
  const nb = [medidor("CPU", n.cpu), medidor("Memória", n.memoria), medidor("Disco", n.disco)];
  if (n.bateria != null) nb.push(medidor("Bateria", n.bateria));
  trocar($("medidores-notebook"), nb);
  const p = e.pc || {};
  trocar($("medidores-pc"), [medidor("CPU", p.cpu), medidor("Memória", p.memoria), medidor("Disco", p.disco)]);
  $("pc-detalhe").textContent = e.pc_online === false ? "desligado ou sem rede"
    : p.livre_gb != null ? `${p.livre_gb} GB livres` : "computador principal";
  bolinha("b-pc", e.pc_online === false ? CORES.vermelho : e.pc_online ? CORES.verde : CORES.apagado);
  $("t-pc").textContent = e.pc_online === false ? "PC · GU desligado" : "PC · GU";
}

function mostrarGoogle(e) {
  if (e.google_erro) { bolinha("b-google", CORES.vermelho); $("t-google").textContent = "Google: reconectar"; return; }
  const d = e.google_dias;
  if (d == null) { bolinha("b-google", e.emails ? CORES.verde : CORES.apagado); $("t-google").textContent = "Google"; return; }
  if (d <= 2) {
    bolinha("b-google", CORES.ambar);
    $("t-google").textContent = d <= 0 ? "Google: renovar hoje" : `Google: renovar em ${d} dia${d === 1 ? "" : "s"}`;
  } else { bolinha("b-google", CORES.verde); $("t-google").textContent = "Google ok"; }
}

function mostrarMusica(m) {
  if (!m) {
    $("m-onde").textContent = "SPOTIFY"; $("m-musica").textContent = "Nada tocando";
    $("m-artista").textContent = ""; $("m-barra").style.width = "0"; return;
  }
  $("m-onde").textContent = `${m.tocando ? "TOCANDO" : "PAUSADO"} NO ${m.dispositivo.toUpperCase()}`;
  $("m-musica").textContent = m.musica;
  $("m-artista").textContent = m.artista;
  $("m-barra").style.width = `${m.progresso}%`;
}

function mostrarConversa(e) {
  $("voce").textContent = e.voce || ""; $("voce").hidden = !e.voce;
  $("jarvis").textContent = e.jarvis || ""; $("jarvis").hidden = !e.jarvis;
  $("conversa").scrollTop = $("conversa").scrollHeight; // resposta longa: mostra o final
}

function mostrarOrbe(estado) {
  $("orbe").className = `orbe ${estado}`;
  $("orbe-texto").textContent = TEXTO_ORBE[estado] || estado.toUpperCase();
  $("orbe-texto").style.color = getComputedStyle($("orbe")).getPropertyValue("--cor");
}

async function atualizar() {
  try {
    const r = await fetch("/estado", { cache: "no-store" });
    const e = await r.json();
    bolinha("b-notebook", CORES.verde);
    mostrarOrbe(e.orbe || "aguardando");
    mostrarConversa(e);
    mostrarClima(e.clima);
    mostrarAgenda(e.agenda, e.google_erro);
    mostrarEmails(e.emails, e.google_erro);
    mostrarTarefas(e.tarefas);
    mostrarPrazos(e.prazos);
    mostrarUso(e.uso);
    mostrarMaquinas(e);
    mostrarGoogle(e);
    if (e.agua) {
      $("t-agua").textContent = `Água ${e.agua.hoje}/${e.agua.meta}`;
      bolinha("b-agua", e.agua.hoje >= e.agua.meta ? CORES.verde : CORES.acento);
    }
    mostrarMusica(e.musica);
  } catch (_) {
    bolinha("b-notebook", CORES.vermelho);
    mostrarOrbe("desligado");
  }
}
setInterval(atualizar, 1000);
atualizar();
