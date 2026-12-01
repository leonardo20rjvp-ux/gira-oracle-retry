# gira-oracle-retry

Tenta criar a VM **gira-server** na Oracle Cloud (Always Free, São Paulo) a cada 20 minutos, até a Oracle liberar vaga de máquina ARM.

- Shape: `VM.Standard.A1.Flex`, 2 OCPU / 12 GB (o teto do Always Free). Imagem: Ubuntu 24.04 ARM.
- Só cria se **não existir** nenhuma instância A1 ativa na conta, pra nunca passar do grátis.
- Quando a VM sair, o workflow **se desliga sozinho**.
- Os logs ficam em **Actions → Criar VM Oracle (gira-server)**.

## Secrets usados

| Secret | O que é |
|---|---|
| `OCI_USER` | OCID do usuário da Oracle |
| `OCI_TENANCY` | OCID da tenancy |
| `OCI_FINGERPRINT` | Fingerprint da chave de API |
| `OCI_KEY` | Chave privada da API (PEM) |
| `SSH_PUB` | Chave pública SSH que vai pra VM |

Pra parar na mão: Actions → workflow → "Disable workflow".
