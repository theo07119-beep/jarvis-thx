// Pessoinha: um rostinho de verdade, com olhos que piscam e boca que mexe
// quando o Jarvis fala (o nivel da voz abre a boca). Desenho original em canvas.
JarvisVisuais.registrar({
  id: "pessoinha",
  nome: "Pessoinha",
  descricao: "Um rostinho com olhos e boca que mexe quando ele fala.",
  paleta: "petroleo",
  hud: false,

  criar() {
    return {
      desenhar(ctx, q) {
        const cx = q.x + q.w / 2;
        const cy = q.y + q.h / 2 + Math.sin(q.t * 1.8) * q.h * 0.012;
        const r = Math.min(q.w, q.h) * 0.30;
        const falando = q.estado === "speaking";
        const ouvindo = q.estado === "listening";
        const pensando = q.estado === "thinking";
        const offline = q.estado === "offline";
        const nivel = Math.min(1, q.nivel || 0);
        const cor = (q.cores && q.cores.primaria) || "#2EA8FF";
        const destaque = (q.cores && q.cores.destaque) || "#8FE3FF";

        // halo suave
        const halo = ctx.createRadialGradient(cx, cy, r * 0.3, cx, cy, r * 2.2);
        halo.addColorStop(0, "rgba(90,180,255," + (0.14 + nivel * 0.25).toFixed(3) + ")");
        halo.addColorStop(1, "rgba(90,180,255,0)");
        ctx.fillStyle = halo;
        ctx.fillRect(q.x, q.y, q.w, q.h);

        // corpo (moletom)
        ctx.fillStyle = "#2363EB";
        ctx.beginPath();
        ctx.roundRect(cx - r * 0.95, cy + r * 0.72, r * 1.9, r * 1.15, r * 0.42);
        ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,0.92)";
        ctx.font = "700 " + Math.round(r * 0.42) + "px 'Segoe UI', sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("</>", cx, cy + r * 1.22);

        // cabeca
        const pele = offline ? "#C9B8A8" : "#F2C29B";
        ctx.fillStyle = pele;
        ctx.beginPath();
        ctx.roundRect(cx - r, cy - r, r * 2, r * 1.92, r * 0.52);
        ctx.fill();
        // orelhas
        ctx.beginPath();
        ctx.arc(cx - r, cy + r * 0.05, r * 0.17, 0, Math.PI * 2);
        ctx.arc(cx + r, cy + r * 0.05, r * 0.17, 0, Math.PI * 2);
        ctx.fill();

        // cabelo espetado
        ctx.fillStyle = "#5C3A20";
        ctx.beginPath();
        ctx.roundRect(cx - r, cy - r, r * 2, r * 0.5, r * 0.4);
        ctx.fill();
        for (let i = 0; i < 7; i++) {
          const x = cx - r * 0.88 + i * r * 0.29;
          ctx.beginPath();
          ctx.moveTo(x, cy - r * 0.62);
          ctx.lineTo(x + r * 0.15, cy - r * 1.28);
          ctx.lineTo(x + r * 0.34, cy - r * 0.62);
          ctx.closePath();
          ctx.fill();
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
          ctx.roundRect(cx - r * 0.27, my - abertura, r * 0.54, Math.min(r * 0.13, abertura), r * 0.05);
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
