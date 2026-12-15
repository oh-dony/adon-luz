# adon luz

Olha a tela do Windows e manda a cor do filme ou do jogo para as lâmpadas, direto na rede de casa.

- A sala (lâmpada do teto, em cima e à esquerda da TV) pega a cor da parte esquerda da tela. O abajur, à direita, pega o terço direito.
- A cor sai em Oklab, que separa os tons do jeito que o olho vê.
- Faixas pretas de filme e a faixa da legenda ficam de fora.
- Luz de ambiente, não Ambilight: os votos de cor se acumulam numa janela de alguns segundos, e a cor só troca se a nova liderou 60% dela, se passou o intervalo mínimo e se o tom andou mais que a histerese. Corte rápido de câmera não troca a luz.
- Três ritmos, ou qualquer ponto entre o Cinema e o Show no controle deslizante:

  | Ritmo | Janela | Troca no mínimo a cada | Histerese | Esmaece em | Saturação |
  |---|---|---|---|---|---|
  | Cinema | 8 s | 10 s | 28° | 3,5 s | × 0,75 |
  | Série | 4 s | 5 s | 20° | 2 s | × 0,85 |
  | Show/Vídeo | 1 s | 1,5 s | 12° | 0,6 s | × 1,0 |

- Tela preta que dura deixa as duas em azul.
- O brilho não muda: cada lâmpada fica no brilho que tu deixou no app ou no controle. Desligada no app, fica desligada.
- Só age com vídeo ou jogo em tela cheia. Fora disso deixa as lâmpadas em paz.

A cor vai pelo canal de ajuste rápido da lâmpada (o mesmo do modo música), que não espera resposta. Esse canal não escolhe a duração do esmaecimento, então ele é feito aqui, em passos pequenos.

## Pelo celular

O programa serve uma página na rede de casa, na porta 8787 (o endereço aparece no menu do ícone). Abra no navegador do celular e peça o PIN: ele aparece num aviso do Windows e no menu do ícone, vale 2 minutos, e depois disso o celular fica pareado. Dá para pôr a página na tela inicial.

Na página: os três ritmos, o controle de velocidade, a cor de cada lâmpada, o brilho delas (só para ver, o brilho continua no app da lâmpada) e Pausar. A escolha fica salva em `ajustes.json`, ao lado do `.exe`. Cada troca de cor vai para o log com horário, ritmo e tom antigo → novo.

`simular_filme.py FILME.mp4` passa um filme pelo mesmo caminho e conta as trocas de cada ritmo.

Funciona com jogo em janela sem borda. Tela cheia exclusiva do jogo pode sair preta: a captura não vê esse modo.

## No Windows

1. Copie `.env.example` para `.env.local` e preencha com as mesmas chaves da Tuya.
2. `build.ps1` gera o `AdonLuz.exe`. Ele abre sem janela e fica num ícone perto do relógio, com o ritmo, o endereço para o celular, Pausar, Só com vídeo ou jogo em tela cheia, Abrir com o Windows e Sair.
3. O que ele faz vai para `adon-luz.log`, ao lado do `.exe`.

Para rodar sem compilar, `iniciar.bat` (precisa de Python 3, `py -3`).
