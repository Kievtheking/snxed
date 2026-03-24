SEÑAL X BOT — versão final pronta para Replit

ARQUIVOS
- main.py
- .env
- .env.example
- requirements.txt
- sticker.webp  <- coloque seu sticker aqui na mesma pasta

O QUE ESTA VERSAO FAZ
- envia sinais automáticos no Telegram
- envia explicação técnica alguns minutos depois
- marca resultado automático via Twelve Data no mercado aberto
- detecta WIN DIRECTO, WIN GALE 1, WIN GALE 2 ou LOSS
- responde o resultado na própria mensagem do sinal
- dispara o sticker de WIN junto com o texto do WIN
- envia conteúdos do canal principal: gráficos, alertas educativos e ranking

PASSO A PASSO RÁPIDO
1. Extraia o zip.
2. Coloque o arquivo sticker.webp na mesma pasta do main.py.
3. Abra o arquivo .env.
4. Preencha estes campos obrigatórios:
   - TELEGRAM_TOKEN
   - TELEGRAM_CHAT_ID
   - TELEGRAM_BOT_TOKENS
   - TELEGRAM_CHAT_IDS
   - TWELVE_DATA_API_KEY
5. Deixe WIN_STICKER=sticker.webp como está.
6. No Replit ou terminal, instale as dependências:
   pip install -r requirements.txt
7. Rode o bot:
   python main.py

COMO PREENCHER O .ENV
- TELEGRAM_TOKEN = token do bot que manda gráficos, alertas e ranking
- TELEGRAM_CHAT_ID = chat id do canal principal
- TELEGRAM_BOT_TOKENS = um ou mais tokens separados por vírgula para os canais de sinais
- TELEGRAM_CHAT_IDS = um ou mais chat ids separados por vírgula na mesma ordem dos tokens
- RESULT_PROVIDER = twelvedata
- TWELVE_DATA_API_KEY = sua chave da Twelve Data

EXEMPLO
TELEGRAM_BOT_TOKENS=token_bot_1,token_bot_2
TELEGRAM_CHAT_IDS=-1001111111111,-1002222222222

OBSERVACOES
- a validação automática de WIN/LOSS foi otimizada para consultar preço só nos momentos necessários
- mercado OTC não é garantido
- se não quiser sticker, deixe WIN_STICKER= vazio
- se quiser rodar só com 1 bot de sinais, basta preencher 1 token e 1 chat id
