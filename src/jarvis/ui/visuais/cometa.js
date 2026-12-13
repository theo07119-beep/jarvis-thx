// Visual "cometa" — Cometa: um nucleo luminoso orbita o centro deixando uma
// cauda de particulas que some atras dele. Pensando, orbita mais rapido;
// falando/ouvindo, o nucleo e a cauda crescem com o nivel da voz.
// Canvas 2D leve: 1 nucleo + cauda de 90 pontos. Cores do tema (q.cores).
(function () {
  "use strict";
  var N = 90;
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hexRgb(hex, padrao) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  JarvisVisuais.registrar({
    id: "cometa",
    nome: "Cometa",
    descricao: "Um cometa orbitando com cauda de luz que reage à voz.",
    paleta: "aurora",
    hud: false,
    criar: function () {
      var angulo = 0;
      var historico = []; // posicoes recentes do nucleo (a cauda)
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.15 : 1);
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h);
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.escura)
            : (q.cores.ouvindo || q.cores.primaria);
          var rgb = hexRgb(cor, [56, 225, 255]);
          var clara = hexRgb(q.cores.clara, [220, 245, 255]);

          // Orbita eliptica; a velocidade segue a agitacao do estado.
          angulo += q.dt * (reduzido ? 0.15 : 1) * (0.35 + q.agitacao * 1.5);
          var raioX = base * (0.30 + q.nivel * 0.05);
          var raioY = base * (0.20 + q.nivel * 0.04);
          var nx = cx + Math.cos(angulo) * raioX;
          var ny = cy + Math.sin(angulo) * raioY;
          historico.unshift({ x: nx, y: ny });
          if (historico.length > N) historico.length = N;

          // Trilho da orbita, bem discreto.
          ctx.strokeStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.14)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.ellipse(cx, cy, raioX, raioY, 0, 0, Math.PI * 2);
          ctx.stroke();

          // Cauda: pontos cada vez menores e mais transparentes.
          var escala = q.previa ? 0.7 : 1;
          for (var i = historico.length - 1; i > 0; i--) {
            var u = i / N; // 0 no nucleo, 1 na ponta da cauda
            var alfa = (1 - u) * (0.35 + q.nivel * 0.5);
            var tam = (1 - u) * (5 + q.nivel * 7) * escala + 0.4;
            ctx.fillStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ","
              + alfa.toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(historico[i].x, historico[i].y, tam, 0, Math.PI * 2);
            ctx.fill();
          }

          // Nucleo com halo.
          var raioNucleo = (7 + q.nivel * 10 + Math.sin(tLocal * 3) * 1.2) * escala;
          var halo = ctx.createRadialGradient(nx, ny, 0, nx, ny, raioNucleo * 4);
          halo.addColorStop(0, "rgba(" + clara[0] + "," + clara[1] + "," + clara[2] + ",0.9)");
          halo.addColorStop(0.35, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.45)");
          halo.addColorStop(1, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0)");
          ctx.fillStyle = halo;
          ctx.beginPath();
          ctx.arc(nx, ny, raioNucleo * 4, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = "rgba(" + clara[0] + "," + clara[1] + "," + clara[2] + ",0.95)";
          ctx.beginPath();
          ctx.arc(nx, ny, raioNucleo * 0.55, 0, Math.PI * 2);
          ctx.fill();

          // Centro calmo: um ponto que respira com o nivel.
          ctx.fillStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ","
            + (0.25 + q.nivel * 0.5).toFixed(3) + ")";
          ctx.beginPath();
          ctx.arc(cx, cy, (3 + q.nivel * 5) * escala, 0, Math.PI * 2);
          ctx.fill();
        },
      };
    },
  });
})();
