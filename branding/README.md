# Threadscast · Identidade visual

[Guia em PDF](Threadscast.pdf) · [Fonte HTML](index.html) · [Onda em SVG](../docs/wave.svg)

Abra o HTML localmente a partir de uma cópia do repositório. Ele usa o CSS e a fonte do site.
Para atualizar o PDF, imprima o guia em A4 com os gráficos de fundo ativados, sem cabeçalhos ou rodapés.

## Gerar as artes

Edite a onda em `docs/wave.svg`. Ela aparece diretamente no site e no guia.
O gerador do ícone acrescenta o arco e o quadrado arredondado.
Com o Edge e o uv instalados, execute na raiz do projeto, nesta ordem:

```powershell
uv run --no-project --with playwright python packaging/render_icon.py
uv run --no-project --with playwright python packaging/render_installer.py
uv run --no-project --with playwright python packaging/render_share.py
```

Confira o ícone em 16 e 32 px, o cabeçalho no celular e a miniatura em tamanho reduzido.
Inclua o ICO, os dois PNGs do instalador e o JPEG de compartilhamento no mesmo commit das fontes.
