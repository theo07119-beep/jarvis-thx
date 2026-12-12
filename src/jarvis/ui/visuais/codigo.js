// Visual "codigo" — Chuva de Codigo: colunas de caracteres verdes caindo,
// estilo Matrix suave. A chuva acelera quando ele pensa e brilha com a voz.
// Canvas 2D leve: colunas fixas, caracteres sorteados de uma lista curta.
(function () {
  "use strict";
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var LETRAS = "アイウエオカキクケコサシスセソ0123456789ABCDEF<>/=+*";

  JarvisVisuais.registrar({
    id: "codigo",
    nome: "Chuva de Código",
    descricao: "Colunas de caracteres verdes caindo, estilo Matrix suave.",
    paleta: "matriz",
    hud: false,
    criar: function () {
      var colunas = [];
      var larguraVista = 0;
      var tLocal = 0;
      function montar(w) {
        larguraVista = w;
        colunas = [];
        var passo = 22;
        var n = Math.max(8, Math.floor(w / passo));
        for (var i = 0; i < n; i++) {
          colunas.push({
            x: (i + 0.5) * passo,
            y: Math.random() * 1.2 - 0.2, // fracao da altura
            vel: 0.10 + Math.random() * 0.22,
            tam: 13 + Math.random() * 7,
            letras: [],
          });
          var c = colunas[i];
          for (var j = 0; j < 18; j++) {
            c.letras.push(LETRAS[Math.floor(Math.random() * LETRAS.length)]);
          }
        }
      }
      return {
        desenhar: function (ctx, q) {
          if (Math.abs(q.w - larguraVista) > 40 || colunas.length === 0) montar(q.w);
          tLocal += q.dt * (reduzido ? 0.1 : 1);
          var velocidade = 0.55 + q.agitacao * 1.15 + q.nivel * 0.7;
          if (q.estado === "offline") velocidade = 0.18;
          ctx.textAlign = "center";
          for (var i = 0; i < colunas.length; i++) {
            var c = colunas[i];
            c.y += q.dt * c.vel * velocidade * (reduzido ? 0.15 : 1);
            if (c.y - 18 * c.tam / q.h > 1.05) {
              c.y = -Math.random() * 0.25;
              c.vel = 0.10 + Math.random() * 0.22;
            }
            // troca um caractere de vez em quando, para a coluna "viver"
            if (Math.random() < 0.08) {
              c.letras[Math.floor(Math.random() * c.letras.length)] =
                LETRAS[Math.floor(Math.random() * LETRAS.length)];
            }
            ctx.font = c.tam + "px 'Cascadia Mono', Consolas, monospace";
            for (var j = 0; j < c.letras.length; j++) {
              var y = q.y + c.y * q.h - j * c.tam * 1.15;
              if (y < q.y - c.tam || y > q.y + q.h + c.tam) continue;
              if (j === 0) {
                ctx.fillStyle = "rgba(228,255,233," + (0.75 + q.nivel * 0.25).toFixed(3) + ")";
              } else {
                var alfa = Math.max(0, 0.62 - j * 0.038) * (0.7 + q.nivel * 0.5);
                ctx.fillStyle = "rgba(46,230,107," + alfa.toFixed(3) + ")";
              }
              ctx.fillText(c.letras[j], q.x + c.x, y);
            }
          }
        },
      };
    },
  });
})();
