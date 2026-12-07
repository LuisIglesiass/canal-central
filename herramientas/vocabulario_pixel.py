"""Regenera app/plantillas/vocabulario_pixel.txt desde pixel.py (así nunca se desincroniza). Uso: python3 herramientas/vocabulario_pixel.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import pixel as P  # noqa: E402

props = [p for p in P.PROPS if not p.startswith("emoji")]
emo = [p for p in P.PROPS if p.startswith("emoji")]
txt = f"""VOCABULARIO DE LAS ESCENAS (Pixel RPG). Use exactly these words inside [VISUAL: pose | face | character | objects | "TEXT" | place].

POSES (hero): {', '.join(P.POSES)}
(attack = sword strike against a problem, block = shield up, cast = magic / a smart move, kneel = defeated or begging, dig = work or side hustle, count = counting coins, drink = potion or boost, read = studying, carry = lifting treasure overhead, throw = throwing money away, dead = game over, flee = escaping a bad deal, victory = sword raised after a boss, offer = paying or giving, sneak = being sneaky, idea = lightbulb moment)

FACES: {', '.join(sorted(P.FACES))}
(greedy = gold dollar eyes, cool = sunglasses, dizzy = knocked out, evil = red eyes)

CHARACTERS (one per scene; a pose or face right after it is for that character, e.g. "goblin greedy", "skeleton laugh"):
{', '.join(c for c in P.CHARS if c not in P.MONSTERS)}
MONSTERS: {', '.join(sorted(P.MONSTERS))}
(dragon = the final boss, use it for INFLATION; golem = a stone giant for recessions and market crashes; mimic = a treasure chest that bites, for scams; thief or ninja = hidden fees; skeleton or zombie = old debts; vampire = subscriptions that drain you; imp = temptation; eye = someone watching your data; cat = a cute companion)
"only" shows the character without the hero.

OBJECTS (0-3; a number in front repeats coins or gold: "3 coins"):
{', '.join(props)}

GEMS: ruby, sapphire, emerald, amethyst, diamond, topaz. POTIONS: health potion, mana potion, poison, elixir, love potion.

PIXEL EMOJIS: {', '.join(emo)}

TEXT in quotes: "$10,000" or "TO THE MOON" in capitals = gold title, "+500 GOLD" / "-20% HP" = combat number, "LEVEL UP" / "GAME OVER" / "BOSS" / "QUEST" / "VICTORY" / "NEW ITEM" = banner, a short thought in lowercase ("why did I buy it") = dialogue box typed letter by letter.

PLACES: {', '.join(sorted(P.PLACES))}
(treasury or bank = savings and interest, market or shop = spending, dungeon or sewer = debt, tavern = lifestyle spending, mine or forge = work, guild = jobs and careers, casino = gambling and speculation, farm = growing money slowly, space = "to the moon" hype, harbor = trade and imports, underwater = sinking or hidden treasure, desert = dry months, snow or ice = frozen accounts, swamp = being stuck, ruins or tomb = old money and lost fortunes, arena = competition, lab = experiments, library = learning, inn = home and rent, graveyard = losses, lava = inflation boss lair, sky or dawn = freedom and happy endings, void = a dark stage for one big idea)

SOUND: the app adds classic 8-bit sound effects automatically (coins, hits, fanfares, the dialogue blip, the dragon roar). Never write sound effects in the narration.

Pick the object that literally matches the sentence (inflation = dragon or percent, scam = mimic or thief, debt = chain or skeleton, emergency fund = shield, insurance = umbrella, compound interest = money tree or money rain, taxes = receipt, loan = contract, budget = scroll or ledger, investing = chart up, bull or gem, market crash = bear, storm cloud or golem, slow growth = snail, luck = dice or clover, saving = piggy bank or safe). Common words work too ("salary", "rent", "insurance").
"""
(ROOT / "app" / "plantillas" / "vocabulario_pixel.txt").write_text(txt, encoding="utf-8")
print("ok", len(props), "objetos")
