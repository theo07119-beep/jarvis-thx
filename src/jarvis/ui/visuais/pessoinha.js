// Pessoinha: um rostinho de verdade, com olhos que piscam e boca que mexe
// quando o Vértice fala (o nivel da voz abre a boca). Desenho original em canvas.
JarvisVisuais.registrar({
  id: "pessoinha",
  nome: "Pessoinha",
  descricao: "Um rostinho com olhos e boca que mexe quando ele fala.",
  paleta: "petroleo",
  hud: false,

  criar() {
    return {
      desenhar(ctx, q) {
        const r = Math.min(q.w, q.h) * 0.30;
        const falando = q.estado === "speaking";
        const ouvindo = q.estado === "listening";
        const pensando = q.estado === "thinking";
        const offline = q.estado === "offline";
        const nivel = Math.min(1, q.nivel || 0);
        const cor = (q.cores && q.cores.primaria) || "#2EA8FF";
        const cfgP = (typeof window !== "undefined" && window.JARVIS_PESSOINHA) || {};
        const roupaCor = cfgP.roupa_cor || "#2363EB";
        const roupaEstilo = cfgP.roupa_estilo || "moletom";
        const cabeloEstilo = cfgP.cabelo || "espetado";
        const gesto = cfgP.gesto || "animado";
        // "pulo" precisa nascer ANTES do cy: usar a const antes da declaracao
        // (mesmo com typeof) lanca ReferenceError e a pessoinha nao abria.
        const pulo = gesto === "engracado" && falando ? Math.abs(Math.sin(q.t * 7)) * r * 0.16 : 0;
        const cx = q.x + q.w / 2;
        const cy = q.y + q.h / 2 + Math.sin(q.t * 1.8) * q.h * 0.012 - pulo;
        // roundRect so existe em Chromium/WebView2 mais novo: sem ele, retangulo comum.
        const rr = (x, y, w, h, raio) => {
          if (typeof ctx.roundRect === "function") ctx.roundRect(x, y, w, h, raio);
          else ctx.rect(x, y, w, h);
        };
        const destaque = (q.cores && q.cores.destaque) || "#8FE3FF";

        // halo suave
        const halo = ctx.createRadialGradient(cx, cy, r * 0.3, cx, cy, r * 2.2);
        halo.addColorStop(0, "rgba(90,180,255," + (0.14 + nivel * 0.25).toFixed(3) + ")");
        halo.addColorStop(1, "rgba(90,180,255,0)");
        ctx.fillStyle = halo;
        ctx.fillRect(q.x, q.y, q.w, q.h);

        // capa de heroi atras do corpo
        if (roupaEstilo === "heroi") {
          ctx.fillStyle = "#C62828";
          ctx.beginPath();
          ctx.moveTo(cx - r * 0.8, cy + r * 0.7);
          ctx.quadraticCurveTo(cx - r * 1.7, cy + r * 1.6, cx - r * 1.25, cy + r * 2.05);
          ctx.lineTo(cx + r * 1.25, cy + r * 2.05);
          ctx.quadraticCurveTo(cx + r * 1.7, cy + r * 1.6, cx + r * 0.8, cy + r * 0.7);
          ctx.closePath(); ctx.fill();
        }
        // bracos gesticulando (atras/ao lado do corpo)
        const peleBraco = offline ? "#C9B8A8" : (cfgP.pele || "#F2C29B");
        for (const lado of [-1, 1]) {
          const ombroX = cx + lado * r * 0.88, ombroY = cy + r * 0.95;
          let maoX, maoY;
          if (gesto === "calmo") { maoX = cx + lado * r * 1.15; maoY = cy + r * 1.7 + Math.sin(q.t * 1.6 + lado) * r * 0.04; }
          else if (falando || ouvindo) {
            const aceno = Math.sin(q.t * (gesto === "engracado" ? 11 : 7) + (lado > 0 ? 0 : 1.4));
            maoX = cx + lado * r * (1.25 + aceno * 0.18);
            maoY = cy + r * (0.35 + Math.cos(q.t * 7 + lado) * 0.22);
          } else { maoX = cx + lado * r * 1.2; maoY = cy + r * 1.55 + Math.sin(q.t * 2 + lado * 2) * r * 0.07; }
          ctx.strokeStyle = roupaCor; ctx.lineWidth = r * 0.34; ctx.lineCap = "round";
          ctx.beginPath(); ctx.moveTo(ombroX, ombroY);
          ctx.quadraticCurveTo(cx + lado * r * 1.3, (ombroY + maoY) / 2, maoX, maoY); ctx.stroke();
          ctx.fillStyle = peleBraco;
          ctx.beginPath(); ctx.arc(maoX, maoY, r * 0.2, 0, Math.PI * 2); ctx.fill();
        }
        // corpo (roupinha editavel)
        ctx.fillStyle = roupaCor;
        ctx.beginPath();
        rr(cx - r * 0.95, cy + r * 0.72 - pulo, r * 1.9, r * 1.15, r * 0.42);
        ctx.fill();
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        if (roupaEstilo === "terno") {
          ctx.fillStyle = "#FFFFFF";
          ctx.beginPath(); ctx.moveTo(cx - r * 0.34, cy + r * 0.74 - pulo);
          ctx.lineTo(cx + r * 0.34, cy + r * 0.74 - pulo); ctx.lineTo(cx, cy + r * 1.5 - pulo);
          ctx.closePath(); ctx.fill();
          ctx.fillStyle = "#C62828";
          ctx.beginPath(); ctx.moveTo(cx - r * 0.09, cy + r * 0.82 - pulo);
          ctx.lineTo(cx + r * 0.09, cy + r * 0.82 - pulo); ctx.lineTo(cx, cy + r * 1.42 - pulo);
          ctx.closePath(); ctx.fill();
        } else if (roupaEstilo === "camisa") {
          ctx.fillStyle = "rgba(255,255,255,0.85)";
          for (let i = 0; i < 3; i++) {
            ctx.beginPath(); ctx.arc(cx, cy + r * (1.0 + i * 0.32) - pulo, r * 0.055, 0, Math.PI * 2); ctx.fill();
          }
        } else {
          ctx.fillStyle = "rgba(255,255,255,0.92)";
          ctx.font = "700 " + Math.round(r * 0.42) + "px 'Segoe UI', sans-serif";
          ctx.fillText(roupaEstilo === "heroi" ? "J" : "</>", cx, cy + r * 1.22 - pulo);
        }

        // cabeca
        const pele = offline ? "#C9B8A8" : (cfgP.pele || "#F2C29B");
        ctx.fillStyle = pele;
        ctx.beginPath();
        rr(cx - r, cy - r, r * 2, r * 1.92, r * 0.52);
        ctx.fill();
        // orelhas
        ctx.beginPath();
        ctx.arc(cx - r, cy + r * 0.05, r * 0.17, 0, Math.PI * 2);
        ctx.arc(cx + r, cy + r * 0.05, r * 0.17, 0, Math.PI * 2);
        ctx.fill();

        // cabelo editavel
        ctx.fillStyle = "#5C3A20";
        if (cabeloEstilo !== "careca") {
          ctx.beginPath();
          rr(cx - r, cy - r, r * 2, r * 0.5, r * 0.4);
          ctx.fill();
        }
        if (cabeloEstilo === "espetado") {
          for (let i = 0; i < 7; i++) {
            const x = cx - r * 0.88 + i * r * 0.29;
            ctx.beginPath();
            ctx.moveTo(x, cy - r * 0.62);
            ctx.lineTo(x + r * 0.15, cy - r * 1.28);
            ctx.lineTo(x + r * 0.34, cy - r * 0.62);
            ctx.closePath(); ctx.fill();
          }
        } else if (cabeloEstilo === "cacheado") {
          for (let i = 0; i < 9; i++) {
            const a = Math.PI * (0.05 + i * 0.11);
            ctx.beginPath();
            ctx.arc(cx - Math.cos(a) * r * 0.92, cy - r * 0.72 - Math.sin(a) * r * 0.34, r * 0.24, 0, Math.PI * 2);
            ctx.fill();
          }
        } else if (cabeloEstilo === "bone") {
          ctx.fillStyle = roupaCor;
          ctx.beginPath(); ctx.arc(cx, cy - r * 0.52, r * 1.02, Math.PI, 0); ctx.fill();
          ctx.beginPath(); rr(cx - r * 0.2, cy - r * 0.62, r * 1.45, r * 0.16, r * 0.08); ctx.fill();
        }

        // olhos: piscam, olham pro lado pensando, arregalam ouvindo
        const pisca = (q.t % 3.6) < 0.13 && !falando;
        const olharX = pensando ? Math.sin(q.t * 2.2) * r * 0.1 : 0;
        const olharY = pensando ? -r * 0.07 : 0;
        for (const lado of [-1, 1]) {
          const ex = cx + lado * r * 0.42;
          const ey = cy - r * 0.08;
          if (pisca || offline) {
            ctx.strokeStyle = "#2A2018";
            ctx.lineWidth = Math.max(2, r * 0.055);
            ctx.lineCap = "round";
            ctx.beginPath();
            ctx.moveTo(ex - r * 0.17, ey);
            ctx.lineTo(ex + r * 0.17, ey);
            ctx.stroke();
          } else {
            ctx.fillStyle = "#FFFFFF";
            ctx.beginPath();
            ctx.ellipse(ex, ey, r * 0.2, r * (ouvindo ? 0.26 : 0.22), 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillStyle = "#33261C";
            ctx.beginPath();
            ctx.arc(ex + olharX, ey + olharY, r * 0.105, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillStyle = "#FFFFFF";
            ctx.beginPath();
            ctx.arc(ex + olharX + r * 0.04, ey + olharY - r * 0.045, r * 0.035, 0, Math.PI * 2);
            ctx.fill();
          }
          // sobrancelha
          ctx.strokeStyle = "#5C3A20";
          ctx.lineWidth = Math.max(2, r * 0.06);
          ctx.lineCap = "round";
          const sobe = ouvindo ? r * 0.07 : 0;
          ctx.beginPath();
          ctx.moveTo(ex - r * 0.2, ey - r * 0.34 - sobe);
          ctx.quadraticCurveTo(ex, ey - r * 0.44 - sobe, ex + r * 0.2, ey - r * 0.34 - sobe);
          ctx.stroke();
        }

        // bochechas
        ctx.fillStyle = "rgba(255,120,120,0.28)";
        for (const lado of [-1, 1]) {
          ctx.beginPath();
          ctx.ellipse(cx + lado * r * 0.66, cy + r * 0.34, r * 0.17, r * 0.1, 0, 0, Math.PI * 2);
          ctx.fill();
        }

        // boca: abre com o nivel da voz quando fala; sorriso quando nao
        const my = cy + r * 0.42;
        if (falando) {
          const abertura = r * (0.1 + nivel * 0.42 + Math.abs(Math.sin(q.t * 15)) * 0.08);
          ctx.fillStyle = "#7A2D2D";
          ctx.beginPath();
          ctx.ellipse(cx, my, r * 0.3, abertura, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = "#FFFFFF";
          ctx.beginPath();
          rr(cx - r * 0.27, my - abertura, r * 0.54, Math.min(r * 0.13, abertura), r * 0.05);
          ctx.fill();
          ctx.fillStyle = "#E56B7A";
          ctx.beginPath();
          ctx.ellipse(cx, my + abertura * 0.55, r * 0.18, abertura * 0.38, 0, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.strokeStyle = "#8A4B3A";
          ctx.lineWidth = Math.max(2, r * 0.06);
          ctx.lineCap = "round";
          ctx.beginPath();
          if (pensando) {
            ctx.moveTo(cx - r * 0.18, my);
            ctx.lineTo(cx + r * 0.18, my - r * 0.04);
          } else {
            ctx.arc(cx, my - r * 0.12, r * 0.3, Math.PI * 0.18, Math.PI * 0.82);
          }
          ctx.stroke();
        }

        // anel de estado
        ctx.strokeStyle = offline ? "rgba(255,92,122,0.5)" : cor;
        ctx.globalAlpha = 0.25 + nivel * 0.6;
        ctx.lineWidth = Math.max(1.5, r * 0.03);
        ctx.beginPath();
        ctx.arc(cx, cy + r * 0.15, r * 1.62, 0, Math.PI * 2);
        ctx.stroke();
        ctx.globalAlpha = 1;
        if (pensando) {
          ctx.fillStyle = destaque;
          for (let i = 0; i < 3; i++) {
            const a = q.t * 3 + i * (Math.PI * 2 / 3);
            ctx.beginPath();
            ctx.arc(cx + Math.cos(a) * r * 1.62, cy + r * 0.15 + Math.sin(a) * r * 1.62, r * 0.055, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      },
    };
  },
});
