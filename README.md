# adon luz

Olha a tela do Windows e manda a cor do filme ou do jogo para as lâmpadas, direto na rede de casa.

- A sala (lâmpada do teto, em cima e à esquerda da TV) pega a cor da parte esquerda da tela. O abajur, à direita, pega o terço direito.
- A cor sai em Oklab, que separa os tons do jeito que o olho vê.
- Faixas pretas de filme e a faixa da legenda ficam de fora.
- Corte de cena troca a cor na hora. Dentro da mesma cena ela muda devagar.
- Tela preta deixa as duas em azul.
- O brilho não muda: cada lâmpada fica no brilho que tu deixou no app ou no controle. Desligada no app, fica desligada.
- Só age com vídeo ou jogo em tela cheia. Fora disso deixa as lâmpadas em paz.

A cor vai pelo canal de ajuste rápido da lâmpada (o mesmo do modo música), que não espera resposta.

Funciona com jogo em janela sem borda. Tela cheia exclusiva do jogo pode sair preta: a captura não vê esse modo.

## No Windows

1. Copie `.env.example` para `.env.local` e preencha com as mesmas chaves da Tuya.
2. `build.ps1` gera o `AdonLuz.exe`. Ele abre sem janela e fica num ícone perto do relógio, com Pausar, Só com vídeo ou jogo em tela cheia, Abrir com o Windows e Sair.
3. O que ele faz vai para `adon-luz.log`, ao lado do `.exe`.

Para rodar sem compilar, `iniciar.bat` (precisa de Python 3, `py -3`).
