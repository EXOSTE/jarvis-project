# Jarvis — Design Spec (Phase 1 : Core)

**Date :** 2026-05-20  
**Scope :** Phase 1 — Moteur central, voix, cerveau Claude, UI de base  
**Stack :** Python, Claude API (Anthropic), Whisper, edge-tts, CustomTkinter  

---

## Contexte

Jarvis est un assistant IA personnel inspiré de l'assistant d'Iron Man. Il combine interaction vocale, interface visuelle et commandes intelligentes. Le projet est construit en 4 phases ; cette spec couvre uniquement la Phase 1 qui constitue le socle sur lequel toutes les phases suivantes s'appuient.

---

## Phases du projet

| Phase | Contenu | Dépend de |
|-------|---------|-----------|
| **1 (ce spec)** | Core engine + voix + Claude brain + UI de base | — |
| **2** | Plugins : PC Control + Dev Assistant | Phase 1 |
| **3** | Plugins : Infos temps réel + IoT | Phase 1 |
| **4** | HUD overlay Iron Man + mémoire avancée | Phases 1-3 |

---

## Architecture

### Structure des fichiers

```
jarvis/
├── main.py                  # Point d'entrée — initialise et lance l'engine
├── engine.py                # Boucle asyncio centrale, orchestre tous les composants
├── bus.py                   # Bus d'événements pub/sub (asyncio.Queue)
│
├── brain/
│   ├── claude_client.py     # Client Claude API avec tool use et injection mémoire
│   ├── memory.py            # Mémoire persistante SQLite
│   └── tools_registry.py   # Registre des tools déclarés par les plugins
│
├── voice/
│   ├── listener.py          # Wake word (pvporcupine) + transcription Whisper
│   └── speaker.py           # Synthèse vocale edge-tts
│
├── plugins/
│   └── base.py              # Classe abstraite BasePlugin
│
└── ui/
    ├── tray.py              # Icône system tray (pystray)
    └── main_window.py       # Fenêtre principale CustomTkinter
```

### Bus d'événements

Le bus est le seul canal de communication entre les composants. Aucun composant n'importe directement un autre.

Événements définis :

| Événement | Émis par | Consommé par |
|-----------|----------|--------------|
| `user_input` | `listener.py` ou `main_window.py` | `engine.py` |
| `jarvis_response` | `engine.py` | `speaker.py`, `main_window.py` |
| `state_change` | `engine.py` | `tray.py`, `main_window.py` |
| `tool_call` | `engine.py` | plugin concerné |
| `tool_result` | plugin concerné | `engine.py` |

États de Jarvis : `idle` | `listening` | `thinking` | `speaking`

---

## Composants

### engine.py
Boucle asyncio principale. Responsabilités :
- Écoute `user_input` sur le bus
- Appelle `claude_client.py` avec l'input et les tools disponibles
- Si Claude retourne un `tool_call` : publie `tool_call` sur le bus, attend `tool_result`, renvoie le résultat à Claude
- Publie `jarvis_response` avec la réponse finale
- Gère les transitions d'état et publie `state_change`

### brain/claude_client.py
- Appels à l'API Claude (modèle `claude-sonnet-4-6`)
- Inclut le prompt caching sur le system prompt (contexte mémoire + liste des tools)
- Gère les boucles tool use : si Claude retourne `tool_use`, boucle jusqu'à obtenir une réponse finale `text`
- Injecte le contexte mémoire depuis `memory.py` dans chaque system prompt

### brain/memory.py
SQLite local (`jarvis_memory.db`). Tables :
- `conversations` : id, timestamp, role (user/assistant), content
- `facts` : id, category, key, value, updated_at (ex: `{"category": "user", "key": "name", "value": "Elone"}`)

Fournit :
- `get_context_summary()` → résumé des N derniers échanges + facts clés, injecté dans le system prompt
- `save_message(role, content)`
- `save_fact(category, key, value)`

### brain/tools_registry.py
Dictionnaire global `{tool_name: {definition, handler}}`. Les plugins appellent `register(tool_def, handler)` au démarrage. `claude_client.py` lit ce registre pour construire la liste `tools` envoyée à Claude.

### voice/listener.py
- Thread dédié, tourne en continu
- Détecte le wake word "Hey Jarvis" via `pvporcupine` (modèle local)
- Après détection : enregistre l'audio (jusqu'au silence), transcrit avec `openai-whisper` (modèle `base` pour la latence)
- Publie `user_input` sur le bus avec le texte transcrit via `asyncio.get_event_loop().call_soon_threadsafe()` (thread-safe car `listener.py` tourne dans un thread OS séparé de la boucle asyncio)
- Input manuel depuis `main_window.py` publie également `user_input` — les deux chemins sont identiques après ce point

### voice/speaker.py
- Écoute `jarvis_response` sur le bus
- Génère l'audio avec `edge-tts` (voix : `en-US-GuyNeural` par défaut, configurable)
- Joue l'audio avec `pygame.mixer`
- Publie `state_change: speaking` au début, `state_change: idle` à la fin

### plugins/base.py
```python
class BasePlugin:
    name: str
    description: str

    def get_tools(self) -> list[dict]:
        """Retourne la liste des tool definitions Claude."""
        ...

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        """Exécute un tool et retourne le résultat sous forme de string."""
        ...

    def setup(self, bus, registry):
        """Enregistre les tools dans le registre et s'abonne au bus."""
        ...
```

### ui/tray.py
- Icône system tray via `pystray`
- Menu : Ouvrir Jarvis | Muet/Activer micro | Quitter
- Couleur de l'icône reflète l'état : gris (idle), vert (listening), orange (thinking), bleu (speaking)
- Écoute `state_change` sur le bus

### ui/main_window.py
- Fenêtre CustomTkinter, thème sombre
- Zone de conversation scrollable (bulles user/Jarvis)
- Indicateur d'état animé en haut
- Champ texte + bouton Envoyer pour input manuel
- Bouton micro (toggle écoute)
- Se cache dans le tray à la fermeture (ne quitte pas le processus)

---

## Configuration

Fichier `config.yaml` à la racine :

```yaml
claude:
  model: claude-sonnet-4-6
  max_tokens: 1024

voice:
  wake_word: "hey jarvis"
  whisper_model: base
  tts_voice: en-US-GuyNeural
  language: fr  # langue de transcription Whisper

memory:
  db_path: jarvis_memory.db
  context_messages: 20
```

Variables d'environnement (`.env`) :
- `ANTHROPIC_API_KEY`
- `PICOVOICE_ACCESS_KEY` (pour pvporcupine wake word)

---

## Gestion des erreurs

- Si Whisper échoue : log + état revient à `idle`, pas de crash
- Si Claude API timeout/erreur : Jarvis répond "Je n'ai pas pu traiter ta demande" et log l'erreur
- Si edge-tts échoue : log uniquement, la réponse texte est quand même affichée dans la fenêtre
- Si un plugin lève une exception dans `handle_tool_call` : le résultat renvoyé à Claude est `"Erreur: {message}"`, Claude adapte sa réponse

---

## Testing

- `tests/test_bus.py` — pub/sub, ordre des événements, multiple consumers
- `tests/test_tools_registry.py` — register, lookup, collision de noms
- `tests/test_memory.py` — save/get conversations et facts, context summary
- `tests/test_claude_client.py` — mock API, boucle tool use, injection mémoire
- `tests/test_engine.py` — flux complet mocké (input → Claude → response)

Pas de tests pour `listener.py` et `speaker.py` en Phase 1 (dépendent du hardware).

---

## Hors scope (Phase 1)

- PC Control, Dev Assistant, IoT, infos météo/web → Phases 2 et 3
- HUD overlay → Phase 4
- Authentification multi-utilisateur
- Déploiement distant / mobile
