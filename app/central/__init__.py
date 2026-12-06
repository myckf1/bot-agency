"""Central de Atendimento para redes sociais (pacote `app/central`).

Caixa de entrada unificada: WhatsApp, Instagram, Facebook, Telegram e
webchat entram pela mesma fila; a IA responde dentro de limites
configurados e o que é complexo, sensível ou comercial vai para um
humano — com aprovação humana antes de qualquer envio sensível.
"""

from app.central import store  # noqa: F401
