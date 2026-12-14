# Threadscast 1.4.0

## Destacar a thread selecionada e abrir a resposta mais recente

Destacar apenas a thread selecionada na barra lateral com um contorno discreto, preservando a cor da conversa e os indicadores de novidade e reprodução.

- Ao trocar de thread, ir à resposta mais recente, mesmo que a última visita tenha terminado em uma resposta antiga.
- Clicar novamente na selecionada percorre as respostas da mais recente para a mais antiga e depois volta ao início.
- Para verificar, clicar em A duas vezes, depois em B e novamente em A. A sequência esperada é A1 → A2 → B1 → A1, com A destacada ao final.

## Consultar e ouvir os próprios prompts no meio da conversa

Mostrar o pedido inicial antes da resposta. Quando o histórico registrar uma orientação adicional durante a resposta, inserir uma caixa entre os trechos do assistente na ordem em que chegaram.

- Começar com cada caixa recolhida em uma linha, com “Você”, as primeiras palavras e reticências se o texto não couber.
- Ao clicar, expandir o prompt completo. Limitar a altura, usar rolagem interna e manter o botão de recolher acessível.
- Oferecer um botão para ouvir o prompt inteiro com a voz escolhida, mesmo com a caixa recolhida. Não incluir prompts na reprodução nem na pré-carga automática das respostas. Só enviar o texto à voz externa quando o usuário pedir a narração daquele prompt.
- Ouvir o prompt não marca a resposta como ouvida.

### Viabilidade e verificação

Em `narrate.py`, os leitores de Claude e Codex já reconhecem mensagens do usuário e usam o primeiro pedido como possível título. O leitor do Codex junta os trechos do assistente por tarefa. Preservar a ordem das intervenções antes dessa junção e excluir instruções automáticas e resultados de ferramentas.

Validar com dados fictícios de ambas as fontes, incluindo um pedido longo e duas intervenções. Se a fonte omitir a posição de uma intervenção, não inventar um ponto de inserção.

## Manter a cor de cada thread desde a primeira importação

Na versão 1.4, `hue_slots` em `narrate.py` sugere as cores iniciais. O perfil local as guarda em `assets/history.js` por identificador de sessão, independentemente da ordem das conversas.

- Na primeira importação de uma thread, escolher uma cor e salvá-la localmente pelo identificador da sessão (`sid`). Na primeira utilização da melhoria, preservar as cores já exibidas.
- Reutilizar essa cor no título, nas mensagens e na barra de reprodução, inclusive após atualizar a página, reiniciar o aplicativo ou ocultar e reexibir a thread.
- Ao importar uma thread nova, preferir uma cor livre entre as visíveis. Se as 12 cores estiverem em uso, permitir repetição sem trocar a cor das anteriores.

### Como verificar

Com três threads abertas na lista, anotar suas cores. Fazer a mais antiga sair da lista, importar uma quarta e atualizar a página. As duas que permaneceram devem manter suas cores. Ao voltar à lista, a primeira deve recuperar a cor original.

## Distinguir linhas e threads já ouvidas

Quem volta à lista deve conseguir identificar o que ainda falta ouvir sem precisar tocar cada áudio de novo.

- **Trecho ouvido** — Cada parágrafo, título, item de lista ou linha de tabela fica levemente acinzentado quando seu áudio termina. Trocar de idioma ou de voz preserva a marcação.
- **Resposta** — O contador ao lado do título mostra quantos trechos terminaram. Um ✓ substitui o contador quando todos os trechos narráveis terminam. Pular para o último deixa os anteriores pendentes.
- **Thread** — O título na barra lateral recebe um ✓ quando todas as respostas listadas com áudio estiverem completas. Trechos novos ficam pendentes sem apagar o progresso anterior.

### Exemplo

Uma thread tem duas linhas. Ao ouvir a primeira em português, só ela fica acinzentada. Ao ouvir a segunda em inglês, o título também fica acinzentado. Se chegar uma terceira linha, ela e o título aparecem com destaque normal.

### Comportamento da versão 1.4

- Iniciar a reprodução retira a bolinha de novidade. Interromper o áudio, preparar o cache e ouvir um prompt não concluem o trecho.
- As marcas antigas da resposta inteira só indicam que ela foi vista, pois não registravam quais trechos terminaram.
- O perfil local guarda as marcas entre sessões. O título considera as respostas listadas, até dez por thread.

## Identificar mensagens novas com uma bolinha

Mostrar o que chegou desde a última visita, mesmo para quem só lê as respostas. A bolinha indica novidade e o cinza indica reprodução. Uma linha pode já ter sido vista e ainda estar por ouvir.

### Comportamento

- Na primeira ativação, usar o histórico existente como ponto de partida. Só as mensagens que chegarem depois recebem a bolinha.
- Mostrar uma bolinha ao lado de cada linha nova e outra no título enquanto houver alguma linha nova na thread.
- Retirar a bolinha quando a linha ficar visível por um breve momento com a janela em foco ou quando o áudio dela começar a tocar. Abrir a thread não marca as linhas fora da tela como vistas.
- Guardar localmente quais mensagens foram vistas entre sessões, sem copiar o texto das conversas.

Se uma thread já ouvida receber uma resposta, o título volta ao destaque normal e ganha a bolinha. Ao ver a resposta, a bolinha desaparece. O título só volta a ficar acinzentado após ouvir a resposta.
