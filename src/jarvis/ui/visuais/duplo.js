// Visual "duplo" — Orbe Duplo: dois orbes luminosos orbitam um ao outro,
// ligados por um fio de luz. Um pulsa com a sua voz, o outro responde;
// pensando, giram mais rapido e se aproximam. HUD minimo.
// Canvas 2D leve: 2 orbes + trilhas curtas. Cores do tema (q.cores).
(function () {
  "use strict";
  var TRILHA = 36;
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
    id: "duplo",
    nome: "Orbe Duplo",
    descricao: "Dois orbes orbitando um ao outro, pulsando com a conversa.",
    paleta: "aurora",
    hud: "minimo",
    criar: function () {
      var angulo = 0;
      var tLocal = 0;
      var trilhas = [[], []];
      function orbe(ctx, x, y, raio, rgb, clara, nivel) {
        var halo = ctx.createRadialGradient(x, y, 0, x, y, raio * 3.2);
        halo.addColorStop(0, rgba(clara, 0.85));
        halo.addColorStop(0.4, rgba(rgb, 0.40 + nivel * 0.3));
        halo.addColorStop(1, rgba(rgb, 0));
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(x, y, raio * 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = rgba(rgb, 0.65 + nivel * 0.35);
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(x, y, raio, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = rgba(clara, 0.9);
        ctx.beginPath();
        ctx.arc(x, y, Math.max(2, raio * 0.28), 0, Math.PI * 2);
        ctx.fill();
      }
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.15 : 1);
          angulo += q.dt * (reduzido ? 0.15 : 1) * (0.45 + q.agitacao * 1.6);
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h);
          var offline = q.estado === "offline";
          var corA = hexRgb(offline ? q.cores.erro : q.cores.primaria, [56, 225, 255]);
          var corB = hexRgb(offline ? q.cores.erro : q.cores.destaque, [255, 178, 63]);
          var clara = hexRgb(q.cores.clara, [220, 245, 255]);

          // Distancia entre os orbes: pensando aproxima, falando afasta um pouco.
          var distancia = base * (0.17 - q.agitacao * 0.035 + q.nivel * 0.03);
          var dx = Math.cos(angulo) * distancia;
          var dy = Math.sin(angulo) * distancia * 0.72;
          var pos = [
            { x: cx + dx, y: cy + dy },
            { x: cx - dx, y: cy - dy },
          ];
          // Quem fala cresce: ouvindo o orbe A, falando o orbe B.
          var pulsoA = q.estado === "listening" ? q.nivel : q.nivel * 0.35;
          var pulsoB = q.estado === "speaking" ? q.nivel : q.nivel * 0.35;
          var raioA = base * 0.055 * (1 + pulsoA * 0.9 + Math.sin(tLocal * 2.4) * 0.06);
          var raioB = base * 0.055 * (1 + pulsoB * 0.9 + Math.cos(tLocal * 2.4) * 0.06);

          // Trilhas.
          for (var i = 0; i < 2; i++) {
            trilhas[i].unshift(pos[i]);
            if (trilhas[i].length > TRILHA) trilhas[i].length = TRILHA;
            var rgb = i === 0 ? corA : corB;
            for (var j = trilhas[i].length - 1; j > 0; j--) {
              var u = j / TRILHA;
              ctx.fillStyle = rgba(rgb, (1 - u) * 0.28);
              ctx.beginPath();
              ctx.arc(trilhas[i][j].x, trilhas[i][j].y, (1 - u) * 4 + 0.5, 0, Math.PI * 2);
              ctx.fill();
            }
          }

          // Fio de luz ligando os dois (curva suave pelo centro).
          ctx.strokeStyle = rgba(clara, 0.22 + q.nivel * 0.45);
          ctx.lineWidth = 1.2 + q.nivel * 2;
          ctx.beginPath();
          ctx.moveTo(pos[0].x, pos[0].y);
          ctx.quadraticCurveTo(cx, cy - Math.sin(tLocal * 1.8) * base * 0.05,
            pos[1].x, pos[1].y);
          ctx.stroke();

          orbe(ctx, pos[0].x, pos[0].y, raioA, corA, clara, pulsoA);
          orbe(ctx, pos[1].x, pos[1].y, raioB, corB, clara, pulsoB);
        },
      };
    },
  });
})();
