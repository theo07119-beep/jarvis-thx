// Visual "prisma" — Prisma: um triangulo de vidro gira devagar no centro;
// um feixe entra pela esquerda e sai pela direita aberto em leque nas cores
// do tema. O leque abre e brilha com o nivel da voz; pensando, gira mais.
// Canvas 2D leve: 1 prisma + 7 raios. Cores do tema (q.cores).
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
  function rgba(rgb, alfa) {
    return "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + "," + alfa.toFixed(3) + ")";
  }

  JarvisVisuais.registrar({
    id: "prisma",
    nome: "Prisma",
    descricao: "Um prisma de vidro que abre a luz em leque com a sua voz.",
    paleta: "nuvem",
    hud: false,
    criar: function () {
      var giro = 0;
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.15 : 1);
          giro += q.dt * (reduzido ? 0.15 : 1) * (0.08 + q.agitacao * 0.45);
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h);
          var raio = base * (0.20 + q.nivel * 0.03);
          var offline = q.estado === "offline";
          var primaria = hexRgb(offline ? q.cores.erro : q.cores.primaria, [43, 167, 155]);
          var escura = hexRgb(q.cores.escura, [30, 127, 122]);
          var destaque = hexRgb(q.cores.destaque, [240, 238, 233]);
          var clara = hexRgb(q.cores.clara, [159, 227, 218]);
          var leque = [clara, primaria, escura, destaque, primaria, clara, escura];

          // Vertices do triangulo (um para cima, girando de leve).
          var pontos = [];
          for (var i = 0; i < 3; i++) {
            var a = -Math.PI / 2 + giro + i * (Math.PI * 2 / 3);
            pontos.push({ x: cx + Math.cos(a) * raio, y: cy + Math.sin(a) * raio });
          }

          // Feixe que entra pela esquerda ate o centro do prisma.
          var entradaX = q.x + q.w * 0.06;
          var grad = ctx.createLinearGradient(entradaX, cy, cx, cy);
          grad.addColorStop(0, rgba(clara, 0));
          grad.addColorStop(1, rgba(clara, 0.35 + q.nivel * 0.5));
          ctx.strokeStyle = grad;
          ctx.lineWidth = 2 + q.nivel * 4;
          ctx.beginPath();
          ctx.moveTo(entradaX, cy + Math.sin(tLocal * 1.4) * base * 0.02);
          ctx.lineTo(cx, cy);
          ctx.stroke();

          // Leque que sai pela direita: abre com o nivel e a agitacao.
          var saidaX = q.x + q.w * 0.94;
          var abertura = base * (0.10 + q.agitacao * 0.14 + q.nivel * 0.22);
          for (var r = 0; r < leque.length; r++) {
            var u = r / (leque.length - 1) - 0.5; // -0.5..0.5
            var fimY = cy + u * 2 * abertura
              + Math.sin(tLocal * 2.2 + r * 0.9) * base * 0.008;
            var g2 = ctx.createLinearGradient(cx, cy, saidaX, fimY);
            g2.addColorStop(0, rgba(leque[r], 0.30 + q.nivel * 0.55));
            g2.addColorStop(1, rgba(leque[r], 0));
            ctx.strokeStyle = g2;
            ctx.lineWidth = 1.6 + q.nivel * 3;
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.lineTo(saidaX, fimY);
            ctx.stroke();
          }

          // Corpo do prisma: facetas translucidas + borda luminosa.
          ctx.beginPath();
          ctx.moveTo(pontos[0].x, pontos[0].y);
          ctx.lineTo(pontos[1].x, pontos[1].y);
          ctx.lineTo(pontos[2].x, pontos[2].y);
          ctx.closePath();
          ctx.fillStyle = rgba(primaria, 0.10 + q.nivel * 0.16);
          ctx.fill();
          ctx.strokeStyle = rgba(clara, 0.55 + q.nivel * 0.4);
          ctx.lineWidth = 1.6;
          ctx.stroke();
          // Faceta interna: do centro a cada vertice.
          ctx.strokeStyle = rgba(primaria, 0.30 + q.nivel * 0.3);
          ctx.lineWidth = 1;
          for (var v = 0; v < 3; v++) {
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.lineTo(pontos[v].x, pontos[v].y);
            ctx.stroke();
          }
          // Nucleo aceso no centro.
          ctx.fillStyle = rgba(destaque, 0.5 + q.nivel * 0.5);
          ctx.beginPath();
          ctx.arc(cx, cy, 3 + q.nivel * 6, 0, Math.PI * 2);
          ctx.fill();
        },
      };
    },
  });
})();
