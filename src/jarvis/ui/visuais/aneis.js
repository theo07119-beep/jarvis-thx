// Visual "aneis" — Aneis de Energia: aneis concentricos girando em sentidos
// opostos ao redor de um nucleo que pulsa com a voz, com faiscas orbitando.
// Pensando, os aneis aceleram; falando, o nucleo acende. Canvas 2D leve.
(function () {
  "use strict";
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hexRgb(hex, padrao) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  JarvisVisuais.registrar({
    id: "aneis",
    nome: "Anéis de Energia",
    descricao: "Anéis girando ao redor de um núcleo que pulsa com a voz.",
    paleta: "nuvem",
    hud: false,
    criar: function () {
      var faiscas = [];
      for (var i = 0; i < 42; i++) {
        faiscas.push({
          anel: i % 3, ang: Math.random() * Math.PI * 2,
          vel: 0.4 + Math.random() * 0.9, tam: 1 + Math.random() * 2.2,
        });
      }
      var tLocal = 0;
      var giro = 0;
      return {
        desenhar: function (ctx, q) {
          var passoTempo = q.dt * (reduzido ? 0.12 : 1);
          tLocal += passoTempo;
          giro += passoTempo * (0.25 + q.agitacao * 0.85);
          var t = tLocal;
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h) * 0.30;
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.primaria)
            : (q.cores.ouvindo || q.cores.primaria);
          var rgb = hexRgb(cor, [95, 200, 190]);
          var raios = [0.55, 0.82, 1.08];
          // aneis tracejados girando em sentidos opostos
          for (var a = 0; a < raios.length; a++) {
            var r = base * raios[a] * (1 + q.nivel * 0.05);
            var dir = a % 2 === 0 ? 1 : -1;
            ctx.strokeStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ","
              + (0.55 - a * 0.13).toFixed(3) + ")";
            ctx.lineWidth = 2.4 - a * 0.5;
            ctx.setLineDash([r * 0.55, r * 0.30]);
            ctx.lineDashOffset = dir * giro * r * 0.9;
            ctx.beginPath();
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.setLineDash([]);
          // faiscas orbitando nos aneis
          for (var i = 0; i < faiscas.length; i++) {
            var f = faiscas[i];
            f.ang += passoTempo * f.vel * (f.anel % 2 === 0 ? 1 : -1) * (0.7 + q.agitacao);
            var rf = base * raios[f.anel] * (1 + q.nivel * 0.05);
            var x = cx + Math.cos(f.ang) * rf;
            var y = cy + Math.sin(f.ang) * rf;
            ctx.fillStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ","
              + (0.45 + q.nivel * 0.5).toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(x, y, f.tam * (1 + q.nivel * 0.7), 0, Math.PI * 2);
            ctx.fill();
          }
          // nucleo pulsante com brilho
          var pulso = 1 + Math.sin(t * 2.4) * 0.05 + q.nivel * 0.45;
          var rn = base * 0.30 * pulso;
          var grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, rn * 2.1);
          grad.addColorStop(0, "rgba(255,255,255," + (0.75 + q.nivel * 0.25).toFixed(3) + ")");
          grad.addColorStop(0.35, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.85)");
          grad.addColorStop(1, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, rn * 2.1, 0, Math.PI * 2);
          ctx.fill();
        },
      };
    },
  });
})();
