# 🎧 Threadscast

**Listen. Monitor. Stay ahead.**

**Leitura em voz alta (TTS) para Claude Code, OpenAI Codex e Markdown**

Ouça a resposta de um agente enquanto trabalha em outro projeto. O Threadscast reúne conversas locais, destaca o trecho narrado e mostra quais tarefas podem precisar da sua atenção.

[Baixar para Windows x64](https://github.com/k10czar/Threadscast/releases/latest) · [Site e guias em português](https://k10czar.github.io/Threadscast/pt-br/) · [Versões de teste](https://k10czar.github.io/Threadscast/pt-br/#preview) · [English](README.md) · [Privacidade](PRIVACY.md)

Quer acompanhar só o consumo? [Veja as cotas do Claude e do Codex](https://k10czar.github.io/Threadscast/pt-br/#usage) no widget flutuante do Windows, mesmo com a narração parada.

![Threadscast 1.9.0 com prompts e respostas de exemplo, luzes de atividade e cotas restantes](docs/threadscast.webp)

## Como começar

1. Baixe o instalador ou o ZIP portátil da versão mais recente e abra o Threadscast no computador onde usa o Claude Code ou o Codex.
2. Em **Settings → Voice languages**, selecione português. Escolha o modelo em **Model** e a voz em **Voice**. Para ouvir em português brasileiro, experimente Faber no Piper ou Dora no Kokoro.
3. Escolha uma conversa na barra lateral. Clique no alto-falante para ouvir a resposta inteira ou em um parágrafo para começar dali.
4. Para ouvir um arquivo Markdown, clique no **+** de **Docs** e escolha o arquivo `.md`.

Na atualização, permita que o instalador feche o app. Se uma versão antiga continuar na bandeja do Windows, escolha **Quit** e tente novamente.

### Versão portátil para Windows x64

Feche o Threadscast, extraia o ZIP inteiro em uma pasta com permissão de escrita e abra **Threadscast.exe**. Mantenha o arquivo `portable.ini` ao lado dele. O Kokoro já vem em `Models` e funciona offline. Se faltar o [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), instale-o antes de abrir o app.

Para atualizar, extraia o novo ZIP em outra pasta e transfira a pasta `Data` com o app fechado. Ela contém preferências, histórico, caminhos dos documentos e vozes adicionais. Não compartilhe essa pasta. As conversas continuam no computador de origem. Use uma edição por vez.

## Como acompanhar os agentes

| Indicador | Significado |
| --- | --- |
| 🟠 Laranja piscando | O agente está trabalhando. |
| 🔴 Vermelho piscando | O agente fez uma pergunta ou ficou três minutos sem atividade. Um comando demorado também pode causar esse aviso. |
| 🟢 Verde fixo | A última resposta terminou e aguarda sua atenção. |
| ✓ na resposta | Você ouviu todos os trechos. A resposta fica com 20% da saturação e a faixa lateral mantém a cor original. |
| ✓ na barra lateral | Todas as respostas listadas da conversa foram ouvidas. A cor volta quando chega texto novo para ouvir. |

Em **Settings → Threads → Clear the green light**, escolha quando apagar o verde no cartão e na barra lateral.

- **When any part starts playing** (padrão) apaga o verde assim que começa a tocar qualquer trecho da resposta mais recente.
- **On hover over the thread or reply** também permite dispensar o aviso passando o mouse sobre a conversa ou sobre a última resposta, sem alterar o progresso.
- **After the entire reply plays** mantém o aviso até você terminar de ouvir todos os trechos daquela resposta, em qualquer ordem.

O painel de uso mostra o saldo e os horários de renovação quando disponíveis. Ao minimizar o app, você pode acompanhar os limites pelo widget do Windows.

## Como encontrar uma conversa antiga

Com **Auto** ligado, o app verifica mudanças a cada 15 segundos enquanto a página está visível ou uma resposta está tocando. Linhas acrescentadas ao fim dessa resposta entram na fila sem interromper o áudio. O Auto confere novamente ao chegar ao fim. Se trechos anteriores forem reescritos, a leitura mantém a ordem original e a próxima atualização após a reprodução traz a revisão. Desligue **Auto** para receber apenas o aviso de novidades. Você pode atualizar na hora com **F5** ou 🔄.

Em **Settings → Threads**, escolha um intervalo de 1 hora a 7 dias. O padrão é de 24 horas desde a última interação, com até dez respostas por conversa. Documentos ficam visíveis independentemente da idade.

O app lê os históricos locais de `~/.claude/projects` e `~/.codex/sessions`. Conversas que só existem na nuvem não aparecem.

## Vozes e privacidade

Piper e Kokoro geram o áudio no computador e funcionam sem internet depois de baixar o modelo. A voz online do Microsoft Edge envia o texto escolhido à Microsoft. Consulte a [política de privacidade](PRIVACY.md) para saber o que o app salva localmente.

## Como sugerir uma funcionalidade

Em **Settings**, clique em **Suggest Feature** ao lado de **Privacy** para abrir um rascunho no GitHub. Você também pode [comentar em um pedido existente](https://github.com/k10czar/Threadscast/issues). As sugestões são públicas. Evite incluir conversas ou dados privados.

## Atalhos

Estes são os padrões do Threadscast 1.9.0. As versões 1.8.1 e 1.9.0-rc.2 usam **K / J** para os cartões e **R** para atualizar.

Em **Settings → Shortcuts**, clique em uma tecla e pressione a nova. Backspace remove o atalho e **Reset** restaura os padrões. As teclas de mídia ficam livres para o player de música.

| Tecla | Ação |
| --- | --- |
| Espaço / Esc | Pausar ou retomar / parar |
| ↑ / ↓ | Cartão visível anterior / seguinte |
| ← / → | Resposta mais antiga / mais recente na mesma conversa |
| L | Ouvir o cartão no topo |
| + / − | Aumentar / diminuir a velocidade |
| F5 | Atualizar as conversas |

Ajuste a velocidade entre 0,5× e 3×. Em **Settings → Speed presets**, configure até oito velocidades e seus atalhos.

## Identidade visual

[Guia de marca (PDF)](branding/Threadscast.pdf) · [Fontes e instruções para gerar as artes](branding/)

## Executar pelo navegador

A [edição experimental para Linux e macOS](README.md#experimental-browser-bundles-for-linux-and-macos) abre o leitor no navegador padrão. A bandeja, o widget flutuante e o instalador são exclusivos da edição Windows.

Para executar pelo código-fonte com Python 3.10 ou superior, use estes comandos no terminal.

```sh
git clone https://github.com/k10czar/Threadscast.git
cd Threadscast
python narrate.py
```

Para integrar ao VS Code com **Ctrl+Alt+O**, consulte as [instruções de instalação](README.md#run-from-source-in-a-browser). O instalador da integração modifica os arquivos de tarefas e atalhos do usuário e cria cópias de segurança.

[Licença MIT](LICENSE)
