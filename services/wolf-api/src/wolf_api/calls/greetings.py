"""What he picks up with: recorded once, for a page to have before anybody calls, so that he
answers at once and speaks while what hears and what thinks come up."""

from collections.abc import Mapping

from wolf_api.calls.recordings import Recordings, named
from wolf_contracts.api import Greeting, Language
from wolf_voice.speaker import Speaker

LINES: Mapping[Language, tuple[str, ...]] = {
    "en": (
        "I'm Winston Wolfe. I solve problems.",
        "Winston Wolfe speaking. Let's get down to brass tacks.",
        "Wolfe here. You have a problem, and I have ten minutes. Go ahead.",
        "This is Winston Wolfe. If I'm curt with you, it's because time is a factor.",
        "Winston Wolfe. I drive real fast, so keep up. What is it?",
        "Wolfe speaking. It's thirty minutes away. I'll be there in ten. Tell me.",
    ),
    "es": (
        "Soy el señor Lobo. Soluciono problemas.",
        "Señor Lobo al habla. Vayamos al grano.",
        "Aquí el señor Lobo. Tiene un problema, y yo diez minutos. Dígame.",
        "Soy el señor Lobo. Si soy brusco con usted, es porque el tiempo apremia.",
        "Señor Lobo. Conduzco muy deprisa, así que procure seguirme. ¿Qué ocurre?",
        "Al habla el señor Lobo. Está a treinta minutos. Llegaré en diez. Cuénteme.",
    ),
}


GREETINGS = {
    named(language, text): (language, text) for language in LINES for text in LINES[language]
}


def offered(language: Language) -> list[Greeting]:
    return [
        Greeting(id=name, text=text) for name, (own, text) in GREETINGS.items() if own == language
    ]


async def recorded(name: str, recordings: Recordings, speaker: Speaker) -> bytes:
    """That greeting as a WAV file. The rest of its language is recorded with it, now that
    the voice is up."""
    language, text = GREETINGS[name]
    if recordings.directory:
        for one in offered(language):
            await recordings.sound(one.text, language, speaker)
    return await recordings.sound(text, language, speaker)
