# RS Portal Contábil

## Arquivos
- `index.html`: o site inteiro (HTML, CSS e JavaScript), com as 1.332 subclasses da CNAE 2.3 embutidas.
- `scripts/atualizar_noticias.py`: lê os feeds RSS dos portais e gera `noticias.json`.
- `.github/workflows/noticias.yml`: roda o script todo dia às 6h17 (horário de Brasília).

## Como publicar com notícias automáticas
1. Crie um repositório no GitHub e envie todos estes arquivos, mantendo as pastas.
2. Em Settings > Pages, publique a partir da branch `main` (ou conecte o repositório na Vercel ou Netlify).
3. Na aba Actions, rode "Atualizar notícias" uma vez manualmente para criar o primeiro `noticias.json`.
4. A partir daí, toda manhã a rotina atualiza as notícias e o site carrega a versão nova sozinho.

Enquanto não existir `noticias.json`, o site mostra as notícias de exemplo.

## Ajustes
- Dados do escritório: bloco `CONFIG` no início do script do `index.html`.
- Portais de notícias: lista `FEEDS` em `scripts/atualizar_noticias.py`. Confira os endereços de RSS antes de publicar.
- O site guarda só título, resumo curto e link para a matéria original.
