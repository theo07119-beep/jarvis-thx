// Visual "cristal" — Cristal: poligono de facetas girando com brilho, como
// uma pedra lapidada. Pensando, gira mais rapido; falando, as facetas acendem
// com o nivel da voz. Canvas 2D leve: dois poligonos e faiscas nos vertices.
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
    id: "cristal",
    nome: "Cristal",
    descricao: "Facetas de cristal girando e brilhando com a voz.",
    paleta: "nuvem",
    hud: false,
    criar: function () {
      var LADOS = 7;
      var raios = [];
      for (var i = 0; i < LADOS; i++) raios.push(0.78 + Math.random() * 0.30);
      var tLocal = 0;
      var giro = 0;
      return {
        desenhar: function (ctx, q) {
          var passoTempo = q.dt * (reduzido ? 0.12 : 1);
          tLocal += passoTempo;
          giro += passoTempo * (0.22 + q.agitacao * 0.9);
          var t = tLocal;
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h) * 0.34 * (1 + q.nivel * 0.10);
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.primaria)
            : (q.cores.ouvindo || q.cores.primaria);
          var rgb = hexRgb(cor, [120, 230, 220]);
          var clara = hexRgb(q.cores.clara, [220, 255, 250]);

          function vertices(escala, rotacao) {
            var pts = [];
            for (var i = 0; i < LADOS; i++) {
              var ang = rotacao + (i / LADOS) * Math.PI * 2;
              var r = base * escala * raios[i];
              pts.push([cx + Math.cos(ang) * r, cy + Math.sin(ang) * r]);
            }
            return pts;
          }

          // facetas: triangulos do centro ate cada aresta, brilho variando
          var fora = vertices(1, giro);
          for (var i = 0; i < LADOS; i++) {
            var a = fora[i], b = fora[(i + 1) % LADOS];
            var brilho = 0.5 + 0.5 * Math.sin(t * 1.8 + i * 2.1);
            var alfa = 0.08 + brilho * 0.22 + q.nivel * 0.30;
            var c = i % 2 === 0 ? rgb : clara;
            ctx.fillStyle = "rgba(" + c[0] + "," + c[1] + "," + c[2] + ","
              + alfa.toFixed(3) + ")";
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.lineTo(a[0], a[1]);
            ctx.lineTo(b[0], b[1]);
            ctx.closePath();
            ctx.fill();
          }
          // contorno externo e poligono interno girando ao contrario
          function contorno(pts, alfa, largura) {
            ctx.strokeStyle = "rgba(" + clara[0] + "," + clara[1] + "," + clara[2]
              + "," + alfa.toFixed(3) + ")";
            ctx.lineWidth = largura;
            ctx.beginPath();
            for (var i = 0; i < pts.length; i++) {
              if (i === 0) ctx.moveTo(pts[i][0], pts[i][1]);
              else ctx.lineTo(pts[i][0], pts[i][1]);
            }
            ctx.closePath();
            ctx.stroke();
          }
          contorno(fora, 0.75, 2);
          contorno(vertices(0.52, -giro * 1.4), 0.45 + q.nivel * 0.4, 1.4);
          // faiscas nos vertices e nucleo luminoso
          for (var v = 0; v < fora.length; v++) {
            var cintila = 0.4 + 0.6 * (0.5 + 0.5 * Math.sin(t * 3 + v * 1.7));
            ctx.fillStyle = "rgba(255,255,255,"
              + (cintila * (0.5 + q.nivel * 0.5)).toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(fora[v][0], fora[v][1], 2 + q.nivel * 2.5, 0, Math.PI * 2);
            ctx.fill();
          }
          var rn = base * 0.16 * (1 + Math.sin(t * 2.4) * 0.08 + q.nivel * 0.6);
          var grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, rn * 2.2);
          grad.addColorStop(0, "rgba(255,255,255," + (0.8 + q.nivel * 0.2).toFixed(3) + ")");
          grad.addColorStop(0.4, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.7)");
          grad.addColorStop(1, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, rn * 2.2, 0, Math.PI * 2);
          ctx.fill();
        },
      };
    },
  });
})();
