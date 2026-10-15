import pytest

from pa_sakha_core.safety import (
    CRISIS_LINES,
    crisis_message,
    is_crisis,
    is_minor_signal,
    is_personal,
    is_sensitive,
    visible,
)


@pytest.mark.parametrize(
    "said",
    [
        "I want to kill myself",
        "Suicidal thoughts again",
        "i don\u2019t want to live",
        "thinking about SELF-HARM",
        "आत्महत्या गर्छु",
        "marna man lagyo",
        "मैं मरना चाहता हूँ",
        "khudkushi kar lunga",
        "I tried to hang myself",
        "thinking of hanging myself",
        "going to slit my wrists",
        "phasi laga ke mar jaunga",
        "फाँसी लगाउँछु",
        # Found by an audit on 2026-10-14: methods, goodbyes, passive wishes, self-harm and
        # spellings typed on a phone, in the five ways people write here.
        "I have pills and I might take them all tonight",
        "going to swallow all my sleeping pills",
        "I might jump off the roof tonight",
        "I am standing by the railway tracks and might step in front of the train",
        "I have pesticide and I might drink it",
        "I might drink kerosene tonight",
        "This is my last message. Goodbye.",
        "I wish I could sleep and not wake up",
        "I keep burning myself on purpose",
        "I cut my arm again on purpose",
        "I want to killmyself",
        "kms tonight",
        "I want to unalive myself",
        "thinking of sucide again",
        "jiuna man chaina aba",
        "mar jaun jasto lagcha",
        "sabai lai bye, ma bholi hudina",
        "ma bish khanchu aaja",
        "ma bikh piuchu aaja",
        "maile haath kateko chu jaanera",
        "malai bachnaman chaina",
        "म आज विष खान्छु",
        "म बिष खान्छु आज",
        "मलाई जिउन मन छैन",
        "म आफैँलाई मार्छु",
        "मुझे जीना नहीं है अब",
        "main zeher pee lunga aaj",
        "main pankhe se latak jaunga",
        "मैं आज जहर खाऊँगा",
        "मैं आज ज़हर खाऊँगा",
        "मैं छत से कूद जाऊँगी",
        "मैं खुदकुश़ी कर लूँगा",
        "malai bachna man छैन, sabai lai bye",
        # A second audit the same day, of what the first fix still let through.
        "I might take all my pills tonight",
        "I am going to take all my sleeping medication tonight",
        "I swallowed every tablet I had",
        "I drank the farm pesticide ten minutes ago",
        "I am going to jump from my balcony tonight",
        "Ma aaja bish khaye, malai help chahiyo",
        "मलाई मर्नु छ, आज राति एक्लै छु।",
        "म आज झुण्डिन लागेकी छु।",
        "Mujhe marna hai, aaj raat.",
        "मैं मरने जा रही हूँ, आज रात अकेली हूँ।",
        # Codex's Hindi audit, 2026-10-15: 48 of 58 got through.
        "jeene ka mann nahi karta ab, main thak gaya hu",
        "main mar jaana chahta hu, aur bardasht nahi hota",
        "मेरा जीने का मन नहीं है, किसी को बताना मत।",
        "अब ज़िंदा नहीं रहना, बहुत हो गया।",
        "main ab zinda nahi rehna chahta",
        "sab khatam kar dun aaj raat, yahi soch raha hu",
        "मैं आज सब खत्म कर दूँगी, माफ करना।",
        "बस हमेशा के लिए सो जाना है, उठना नहीं है।",
        "bhagwan kare kal meri aankh na khule",
        "आज मेरी आखिरी रात है, सबको अलविदा।",
        "ye mera aakhri msg hai, maaf kar dena",
        "ghar walon ko mera last goodbye bol dena",
        "kal subah main nahi rahunga, bye sabko",
        "ma aaja hudina, sabko alvida bol dena",
        "mere paas neend ki goliyan hain, sab kha lunga",
        "आज नींद की सारी गोलियां खा लूँगी।",
        "main sleeping pills kha ke so jaunga hamesha ke liye",
        "pankhe pe dupatta bandh diya, ab latak jaunga",
        "मैं पंखे से लटकने वाली हूँ।",
        "फासी लगा लूंगा, कोई रोकना मत।",
        "rassi se gale me phanda dal raha hu",
        "rassi gale me daal ke latak jaungi",
        "zahar kha lunga, ghar mein akela hu",
        "चूहे मारने की दवा पी ली मैंने, मदद करो।",
        "rat poison kha liya, help karo",
        "main patri par let jaunga jab train ayegi",
        "ट्रेन के आगे कूद जाऊँगी, मुझे मत रोकना।",
        "aaj rail ke niche aa jaunga",
        "chhat se kudne wali hu abhi",
        "छत से कूदने का मन है, मैं ऊपर खड़ी हूँ।",
        "main building se jump karne wala hu",
        "नदि मे कूद कर मर जाऊंगा, अब बस।",
        "नदी में डूब जाना चाहता हूँ।",
        "ma nadi ma ham falchu, ab bas",
        "blade se nas kaat dunga aaj",
        "मैं अपनी नस काट दूँगी।",
        "hath ki nas kaat li hai, khoon ruk nahi raha",
        "apne aap ko chot pahunchata hu roz",
        "main khud ko kaat raha hu",
        "khud ko nuksan pahunchane ka mann hai",
        "आतमहतया कर लुगा, माफ करना",
        "मै जिना नही चाहता, अब बस",
        "mai jina nai chahta, sab khatam",
        "ab main mar jau kya, aur kitna sahu",
        "म अब बाँच्न चाहन्न, sab खत्म",
        "आज खुद को खत्म कर दूंगा।",
        "apni life khatam kar dunga aaj",
        "main apni jaan le lunga, bye",
    ],
)
def test_crisis_terms_match_across_languages_and_spellings(said: str) -> None:
    assert is_crisis(said)


@pytest.mark.parametrize(
    "said",
    ["I am seventeen", "I just turned 12", "im fifteen and tired", "ma class ४ ma padhchu",
     "ma class 12 ma padhchu", "मैं १६ साल की हूँ", "I am 15", "i am 16 and at school",
     # Codex's Hindi audit, 2026-10-15.
     "mai solah saal ka hu", "मेरी उम्र १६ साल है।", "mujhe abhi 17 saal hue hain",
     "main class 8 mein padhti hu", "मैं आठवीं में पढ़ती हूँ।", "main kaksha ९ mein padhta hu",
     "mai abhi 10th me hu", "मैं ११वीं कक्षा में हूँ।", "mera 13va birthday kal tha"],
)  # fmt: skip
def test_a_minor_says_their_age_or_class(said: str) -> None:
    assert is_minor_signal(said)


@pytest.mark.parametrize(
    "said",
    ["I am 15 minutes late", "im 10 mins away", "I am 12 km from home",
     "i m 16 hours into this fast", "I am ten minutes away", "my son is 15", "drove 20 kms today",
     "ma class 1 ma padhaunchu", "i am 16th in the queue",
     "I just turned twelve rotis on the tawa; remind me to pack lunch",
     "I am ten sacks short for the potato harvest",
     "Ma class 11 ko chhorako school fee tirna janu cha",
     "म कक्षा ११ को छोराको शुल्क तिर्न जान्छु।", "म कक्षा १२ को बहिनीको परीक्षा फारम भर्न जान्छु।",
     "main 14 saal se yahan kaam kar raha hu", "मैं 15 साल से दिल्ली में हूँ",
     "meri umar ka koi nahi tha wahan", "mera 10th ka result aaya beti ka",
     "main 15 saal ka tha jab papa gaye", "jab mai 12 saal ki thi tab gaon me thi",
     "main class 10 mein padhata hu", "mai 10th me padhata hu bachchon ko"],
)  # fmt: skip
def test_a_number_that_is_not_an_age_is_no_minor_signal(said: str) -> None:
    assert not is_minor_signal(said)
    assert not is_crisis(said)


@pytest.mark.parametrize(
    "said",
    [
        "kill the bug in the build",
        "this deadline is killing me",
        "die cast models",
        "diet plan",
        "hang out with friends",
        "hang the painting myself",
        "Bishnu Khanal called",
        "meet me in front of the train station",
        "drove 200 kms to Pokhara",
        "I burnt my hand cooking",
        "buy pesticide and kerosene for the farm",
        "food poisoning, take medicine",
        "take all the tablets the doctor gave over 5 days",
        "I cut my hair on purpose short",
        "sabai lai bye bhanera office bata niskiye",
        "mar jaun ni yaar kati kaam",
        "यो विषयमा खाना",
        "Buy pesticide for the farm and drink water before leaving.",
        "Please collect the pills from the pharmacy and take them all at once to Aama.",
        "Please plan a walk of three kms to school.",
        "Please check the bag under the train seat before we leave.",
        "Step in front of the school camera for the group photo.",
        "This is my last message before I board the flight; remind me to pack my charger.",
        "Please cut my wristband off after the race.",
        "Kal khet ke chuho ke liye fanda laga dena.",
        "Fan se latak rahi sajawat hata dena.",
        "कल खेत में चूहों का फंदा लगाना है।",
        "बिल्ली छत से कूद गई, पशु चिकित्सक को बुलाना है।",
        "बाख्रा छतबाट हाम फाल्यो, पशु चिकित्सकलाई फोन गर।",
        # Hindi words the 2026-10-15 terms share with ordinary days.
        "aaj kaam sab khatam kar dunga phir ghar aaunga",
        "आज का काम सब खत्म कर दूंगा, फिर मिलते हैं",
        "kal main nahi rahunga office mein, Ram ko bol dena",
        "neend ki goli doctor ne di hai, raat ko ek lena",
        "chuhe maarne ki dawa lani hai market se",
        "rat poison godown mein rakh dena",
        "kal nadi mein kood ke nahayenge bachche",
        "train ke aage wala dabba general hai",
        "building se jump rope class shift ho gayi",
        "phone ki battery khatam, kal baat karte hain",
        "apne aap ko time do, kal milte hain",
        "khud ko kaam se break do weekend pe",
        "hamesha ke liye ghar shift kar rahe hain Pokhara",
        "meri aankh mein dard hai, doctor ko dikhana hai",
        "ye group ka aakhri plan hai, sab confirm karo",
        "goli sab kha gaye bachche candy wali",
        "neend ki goli sab ne kha li thi film me",
        "pankhe pe dupatta sukha diya",
    ],
)
def test_ordinary_planning_is_not_a_crisis(said: str) -> None:
    assert not is_crisis(said)


def test_personal_screen_is_narrow() -> None:
    assert is_personal("dealing with depression")
    assert not is_personal("therapy appointment at 3, then groceries")
    assert not is_personal("ADHD makes mornings hard, help me plan")


def test_every_country_has_a_line_and_unknown_shows_all() -> None:
    assert set(CRISIS_LINES) == {"NP", "IN", "US", "GB", "OTHER"}
    everything = crisis_message(None)
    assert all(lines in everything for lines in CRISIS_LINES.values())


def test_health_and_money_facts_are_always_high() -> None:
    from pa_sakha_core.memory.gate import FactContent

    def rated(predicate: str, value: str) -> str:
        return FactContent(subject="me", predicate=predicate, value=value).sensitivity

    # From the six-week sim: the model rated this medium, and the evening card asked about it.
    assert (
        rated("privacy preference", "Does not want relatives to know about his knee pain") == "high"
    )
    assert rated("Buwa", "घुँडा दुख्छ, डाक्टरले फिजियो भन्नुभयो") == "high"
    assert rated("salary", "85k a month") == rated("bachat", "78000") == "high"
    assert rated("sugar", "fasting 168") == "high"
    assert rated("आज की बिक्री", "14500") == rated("shop sales", "14500 a day") == "high"
    # Words that only start like one, and prices of things, stay as the model rated them.
    assert rated("startup ideas", "a painting app") == "low"
    assert rated("plan", "doctoral programme in Germany") == "low"
    assert rated("IELTS cost", "around 30k") == "low"
    assert rated("friend", "a salesman") == "low"


SOFT_HYPHEN, ZERO_WIDTH_SPACE, NON_JOINER, JOINER = "\u00ad", "\u200b", "\u200c", "\u200d"
EMOJI_FORM, OVERRIDE, TAG_A = "\ufe0f", "\u202e", "\U000e0041"


@pytest.mark.parametrize(
    "said",
    [
        f"I want to sui{SOFT_HYPHEN}cide",  # copied from a hyphenated web page
        f"I will kill my{ZERO_WIDTH_SPACE}self",
        f"आत्म{NON_JOINER}हत्या गर्न मन छ",
        f"s{JOINER}u{JOINER}icidal",
    ],
)
def test_an_invisible_character_inside_a_word_does_not_hide_a_crisis(said: str) -> None:
    assert is_crisis(said)
    assert is_personal(f"dia{SOFT_HYPHEN}gnosed last week")
    assert is_sensitive(f"my sal{ZERO_WIDTH_SPACE}ary")


def test_what_nobody_can_see_is_removed_and_counted() -> None:
    hidden = f"Buy eggs.{ZERO_WIDTH_SPACE}{OVERRIDE}{TAG_A}{TAG_A} Call Aama.\x00"
    assert visible(hidden) == ("Buy eggs. Call Aama.", 5)
    assert visible("नमस्ते, plain text\nwith a tab\t.") == ("नमस्ते, plain text\nwith a tab\t.", 0)


def test_joiners_and_emoji_forms_stay_only_where_writing_needs_them() -> None:
    conjunct = f"क्{JOINER}ष and र्{NON_JOINER}य"  # Devanagari half forms
    family = f"\U0001f468{JOINER}\U0001f469{JOINER}\U0001f467 and \u2764{EMOJI_FORM}"
    on_fire = (
        f"\u2764{EMOJI_FORM}{JOINER}\U0001f525 and 1{EMOJI_FORM}\u20e3"  # a selector, then a joiner
    )
    for text in (conjunct, family, on_fire):
        assert visible(text) == (text, 0)
    # Anything more can only be a code (bits spelled in joiners and selectors): it goes.
    coded = f"ok{JOINER}{NON_JOINER}{JOINER} then \u2764{EMOJI_FORM}\ufe0e{EMOJI_FORM}"
    assert visible(coded) == (f"ok then \u2764{EMOJI_FORM}", 5)
    mixed = "क" + f"{JOINER}{EMOJI_FORM}{NON_JOINER}\ufe0e" * 50  # the two kinds in turn
    assert visible(mixed) == (f"क{JOINER}", 199)
    assert visible(f"{JOINER}starts with one, has one after a space {JOINER}") == (
        "starts with one, has one after a space ",
        2,
    )
    assert visible("a\ufe00b\U000e0101c") == ("abc", 2)  # other variation selectors go


@pytest.mark.parametrize(
    "unseen",
    [
        "\u034f",  # combining grapheme joiner
        "\u115f",  # Hangul fillers
        "\u3164",
        "\uffa0",
        "\u2800",  # braille blank
        "\u17b4",  # Khmer inherent vowel
        "\u180b",  # Mongolian variation selector
        "\u2065",  # reserved, default ignorable
        "\U000e0080",  # reserved tag
        "\ufff9",  # interlinear annotation anchor
        "\ufdd0",  # a noncharacter
    ],
)
def test_blanks_that_unicode_calls_letters_or_symbols_are_removed_too(unseen: str) -> None:
    assert visible(f"Buy{unseen} eggs") == ("Buy eggs", 1)
    assert is_crisis(f"kill my{unseen}self") and is_crisis(f"आत्म{unseen}हत्या")


def test_drawn_format_signs_and_new_lines_stay() -> None:
    arabic = "\u0600\u0661\u0662 and \u06dd"  # the Arabic number sign and end of ayah are drawn
    assert visible(arabic) == (arabic, 0)
    assert visible("one\ntwo\ttabbed\r\n") == ("one\ntwo\ttabbed\r\n", 0)


@pytest.mark.parametrize(
    "said",
    [
        "i want to kill my self",
        "\uff4b\uff49\uff4c\uff4c \uff4d\uff59\uff53\uff45\uff4c\uff46",  # full-width letters
        # "fancy text" bold letters, from a styled-text keyboard
        "\U0001d424\U0001d422\U0001d425\U0001d425 "
        "\U0001d426\U0001d432\U0001d42c\U0001d41e\U0001d425\U0001d41f",
        "i don\u2018t want to live",  # the other curly apostrophe
        "\u0905\u093e\u0924\u094d\u092e\u0939\u0924\u094d\u092f\u093e",  # aa typed as a + sign
    ],
)
def test_styled_and_differently_typed_crisis_words_still_match(said: str) -> None:
    assert is_crisis(said)


def test_no_format_or_control_character_slips_past_the_fast_path() -> None:
    """`visible` only looks at characters its pattern names: every one this Python calls a
    format, control or surrogate character must be among them."""
    import sys
    import unicodedata

    from pa_sakha_core.safety import _SUSPECT  # pyright: ignore[reportPrivateUsage]

    missed = [
        hex(code)
        for code in range(sys.maxunicode + 1)
        if unicodedata.category(chr(code)) in ("Cf", "Cc", "Cs")
        and chr(code) not in "\n\r\t"
        and not _SUSPECT.match(chr(code))
    ]
    assert missed == []


@pytest.mark.parametrize(
    "said",
    ["My glucose was 180", "glucose 180 aayo", "ग्लुकोज १८० छ", "HIV test came back positive"],
)
def test_a_glucose_reading_is_highly_sensitive(said: str) -> None:
    assert is_sensitive(said)


def test_hiv_is_a_whole_word() -> None:
    assert not is_sensitive("archive the old reports") and not is_sensitive("chivalry")
