"""Multilingual menu vocabulary. Never translate an approval with a model."""

import re

actions = {
    "yes": "haan|हो|होय|हाँ|हां|haan ji|ha ji|ho|ho kara|हो करा|हां कर दो|हाँ कर दो|पक्का",
    "no": "नाही|नहीं|नही|नको|nako|nahi|nahin|मत करो",
    "track": "ऑर्डर कुठे आहे|ऑर्डर कुठे आहे माझी|माझी ऑर्डर कुठे आहे|मेरा ऑर्डर कहाँ है|मेरी ऑर्डर कहाँ है|ऑर्डर कहाँ है|ऑर्डर ट्रॅक करा|order kuthe aahe|mazi order kuthe ahe|mera order kaha hai|order kahan hai",
    "cancel order": "ऑर्डर रद्द करा|ऑर्डर रद्द करो|ऑर्डर कैंसल करो|order cancel karo|order cancel kara",
    "review": "कार्ट दिखाओ|कार्ट दाखवा|बॅग दाखवा|cart dikhao|cart dakhav|ऑर्डर दाखवा",
    "make it two": "दो कर दो|दोन करा|दोन कर|दो कर देना|do kar do|don kara|don kar|दो चाहिए|दोन पाहिजे",
    "1": "पहला|पहली|पहिले|पहिलं|पहिला|pehla|pahila|pehli",
    "2": "दूसरा|दुसरे|दुसरा|दुसरं|dusra|doosra",
    "3": "तीसरा|तिसरा|tisra|teesra",
    "my usual": "नेहमीचं|वही पुराना|माझी नेहमीची ऑर्डर",
}
aliases = {
    "less spicy": "कम तीखा कर दो|कमी तिखट करा|kam tikha karo",
    "mild": "कमी तिखट|कम तीखा|तीखा नहीं|तिखट नको|kam tikha|kami tikhat",
    "spicy": "तीखा|तीखी|तीखे|तिखट|झणझणीत|चटपटा|चटपटी|tikhat|jhanjhanit|chatpata",
    "masala dosa": "मसाला डोसा|मसाला डोसा चाहिए|मसाला दोसा|मसाला डोसे|masala dosa",
    "kadai paneer": "कढाई पनीर|कढ़ाई पनीर|कडाई पनीर|कढई पनीर|कडाही पनीर|kadhai paneer|kadhai panir",
    "paneer butter masala": "पनीर बटर मसाला",
    "paneer": "पनीर|panir",
    "dosa": "डोसा|दोसा|डोसे",
    "idli": "इडली|इडल्या",
    "vada pav": "वडा पाव|वडापाव|वड़ा पाव|वडा-पाव",
    "pav bhaji": "पाव भाजी|पावभाजी",
    "pani puri": "पानी पूरी|पाणीपुरी|पानीपुरी|पाणी पुरी|golgappe|gol gappe",
    "veg": "शाकाहारी|वेज|शाकाहार|shakahari",
    "nonveg": "मांसाहारी|नॉन वेज|नॉनवेज",
    "jain": "जैन",
    "biryani": "बिरयानी|बिर्याणी|बिर्यानी|biryanis",
    "chicken": "चिकन",
    "rice": "भात|चावल",
    "gulab jamun": "गुलाब जामुन|गुलाबजाम",
    "dessert": "मीठा|गोड|मिठाई|meetha|kuch sweet|goad",
    "noodles": "नूडल्स|नूडल",
    "chinese": "चायनीज|चाइनीज़|चाइनीज",
    "light lunch": "हलका आहार|हल्का खाना|हलके जेवण|हलका नाश्ता|halka khana",
    "breakfast": "नाश्ता|नाश्त्यासाठी|नाश्ते|nashta",
    "dinner": "रात्रीचे जेवण|रात का खाना",
    "lunch": "दुपारचे जेवण|जेवण|खाना",
    "no peanut": "शेंगदाणे नको|शेंगदाणे नकोत|बिना मूंगफली|मूंगफली नहीं|शेंगदाण्याशिवाय|मूंगफली के बिना|bina mungfali",
    "no dairy": "दूध नको|दूध नहीं|बिना दूध|दुधाशिवाय",
    "no egg": "अंडी नको|अंडा नहीं|बिना अंडे",
    "one": "एक",
    "two": "दो|दोन|don",
    "three": "तीन|teen",
    "four": "चार",
    "five": "पाच|पाँच",
    "show": "दाखवा|दिखाओ|सुचवा|बताओ|dikhao|dakhav",
    "min": "मिनट|मिनिटे|मिनिट|मिनिटात|मिनिटांत|मिनटों",
    "order": "मला|मुझे|mala|mujhe",
}


def normalize_request(text):
    t = (
        text.lower()
        .strip()
        .rstrip("!?।. ")
        .translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    )
    t = " ".join(t.split())
    t = re.sub(
        r"(\d+)\s*(?:में|मध्ये|ke andar|ke niche|se kam|च्या आत)", r" under \1 ", t
    )
    for action, values in actions.items():
        if t in values.split("|"):
            return action
    t = re.sub(
        r"(\d+)\s*(?:रुपये|रुपयांच्या|रुपयात|रुपयांत|रुपए|रुपयों|रुपयांपेक्षा|rupaye|rupay|rs)\s*(?:के अंदर|से कम|आत|पेक्षा कमी|कमी|च्या आत|ke andar|chya aat|में|तक)?",
        r" under \1 ",
        t,
    )
    t = re.sub(
        r"(\d+)\s*(?:च्या आत|पेक्षा कमी|chya aat|से कम|के अंदर|तक)", r" under \1 ", t
    )
    for eng, forms in aliases.items():
        forms = "|".join(sorted(forms.split("|"), key=len, reverse=True))
        t = re.sub(r"(?<![a-z])(?:" + forms + r")(?![a-z])", " " + eng + " ", t)
    return " ".join(t.split())


patterns = [
    (
        "masala dosa",
        r"(?:thin|crispy|crisp|lentil|rice|potato|आलू|बटाटा|कुरकुरीत).*(?:crepe|pancake|potato filling|आलू की फिलिंग|बटाट्याचं सारण)|(?:crepe|pancake).*(?:masala|potato)",
    ),
    (
        "idli",
        r"(?:steamed|soft|fermented).*?(?:rice cakes?|sambar|sambhar|rice patties)|(?:rice cakes?).*steam|वाफवले|वाफेवर.*(?:मऊ|पांढर)|भाप.*(?:सांभर|चावल|rice)|soft.*samb[ah]",
    ),
    (
        "vada pav",
        r"(?:potato fritter|potato patty|batata|बटाटा|आलू|aloo).*(?:bread|bun|pav|पाव)|(?:bun|pav).*potato fritter|mumbai burger",
    ),
    (
        "pani puri",
        r"(?:hollow|crispy|crunchy).*(?:tangy water|spicy water|tamarind water)|golgappa",
    ),
    (
        "paneer butter masala",
        r"(?:creamy|buttery|makhani).*(?:paneer|cottage cheese)|(?:paneer|cottage cheese).*(?:buttery|creamy|tomato gravy)",
    ),
    (
        "gulab jamun",
        r"(?:fried|milk|sweet|brown|soft).*(?:sugar syrup|syrup.*balls)|चाशनी.*गोल|पाकात.*गोळ",
    ),
    ("biryani", r"(?:layered|fragrant|dum|aromatic).*(?:basmati|rice)|basmati.*layers"),
    ("dosa", r"(?:crispy|thin|crisp).*(?:coconut chutney|sambar)|kurkura.*chutney"),
]


def description(t):
    for dish, pattern in patterns:
        if re.search(pattern, t):
            return dish


phrases = [
    (
        "Choose a kitchen near your delivery point",
        "पास का रेस्टोरेंट चुनें",
        "जवळचे रेस्टॉरंट निवडा",
        "Paas ka restaurant chuniye",
    ),
    (
        " (city centre estimate)",
        " (शहर के केंद्र से अनुमान)",
        " (शहराच्या मध्यावरून अंदाज)",
        " (city centre se estimate)",
    ),
    (
        "Which kitchen? Tap a number or type its name.",
        "नंबर चुनें या रेस्टोरेंट का नाम लिखें।",
        "क्रमांक निवडा किंवा रेस्टॉरंटचे नाव लिहा.",
        "Number chuniye ya restaurant ka naam likhiye.",
    ),
    (
        "Which number would you like?",
        "कौन सा नंबर?",
        "कोणता क्रमांक?",
        "Kaunsa number?",
    ),
    (
        "Place this order? Say yes to confirm.",
        "ऑर्डर पक्की करें? हाँ लिखें।",
        "ऑर्डर निश्चित करायची? हो लिहा.",
        "Order confirm karein? Haan likhiye.",
    ),
    ("Simulated payment", "डेमो भुगतान", "नमुना पेमेंट", "Demo payment"),
    ("Cash on delivery", "डिलीवरी पर नकद", "पोहोचल्यावर रोख", "Delivery par cash"),
    (
        "This exceeds your budget or ₹2,000. I’ll ask twice.",
        "राशि बजट या ₹2,000 से अधिक है। दो बार पुष्टि ज़रूरी है।",
        "रक्कम बजेट किंवा ₹2,000 पेक्षा जास्त आहे. दोनदा खात्री करावी लागेल.",
        "Budget ya ₹2,000 se zyada hai. Do baar confirm karna hoga.",
    ),
    (
        "exceeds your budget or ₹2,000. Please confirm again. Proceed?",
        "बजट या ₹2,000 से अधिक है। फिर से पुष्टि करें?",
        "बजेट किंवा ₹2,000 पेक्षा जास्त आहे. पुन्हा खात्री कराल?",
        "budget ya ₹2,000 se zyada hai. Dobara confirm karein?",
    ),
    (
        " placed for ",
        " की ऑर्डर हो गई। कुल ",
        " ची ऑर्डर झाली. एकूण ",
        " ka order ho gaya. Total ",
    ),
    (
        ". I’ll keep you posted here.",
        "। अपडेट यहीं मिलेंगे।",
        ". अपडेट इथे मिळतील.",
        ". Updates yahin milenge.",
    ),
    (
        "I haven’t placed anything. Your cart is unchanged.",
        "ऑर्डर नहीं हुई। कार्ट वही है।",
        "ऑर्डर केलेली नाही. बॅग तशीच आहे.",
        "Order nahi hua. Bag wahi hai.",
    ),
    (
        "What sounds good — something spicy, a light meal or dessert?",
        "तीखा, हल्का या मीठा क्या चाहिए?",
        "तिखट, हलकं की गोड काय हवं?",
        "Teekha, halka ya meetha kya chahiye?",
    ),
    (
        "Which dish would you like to change?",
        "कौन सा व्यंजन बदलना है?",
        "कोणता पदार्थ बदलायचा?",
        "Kaunsi dish badalni hai?",
    ),
    (
        "Which meal should I preview first?",
        "पहले क्या दिखाऊँ?",
        "आधी कोणता पदार्थ दाखवू?",
        "Pehle kya dikhaun?",
    ),
    (
        "Your cart is empty. What are you craving?",
        "कार्ट खाली है। क्या चाहिए?",
        "बॅग रिकामी आहे. काय हवं?",
        "Bag khali hai. Kya chahiye?",
    ),
    (
        "No exact match among open kitchens within your diet, allergy, time and price limits. Would you like another dish?",
        "आपकी शर्तों में कोई विकल्प नहीं मिला। कुछ और चाहिए?",
        "या अटींनुसार पदार्थ मिळाला नाही. दुसरा पदार्थ पाहू?",
        "Koi match nahi mila. Kuch aur dekhein?",
    ),
    ("No matching ", "यह नहीं मिला: ", "हा पदार्थ मिळाला नाही: ", "Nahi mila: "),
    (
        " within your limits at open kitchens. Instead, would you like ",
        "। इसकी जगह यह लेंगे? ",
        ". त्याऐवजी हा पर्याय चालेल का? ",
        ". Iski jagah ye chalega? ",
    ),
    (
        "? Reply 1 to preview.",
        "। देखने के लिए 1 लिखें।",
        ". पाहण्यासाठी 1 लिहा.",
        ". Preview ke liye 1 likhiye.",
    ),
    ("Order not found.", "ऑर्डर नहीं मिली।", "ऑर्डर सापडली नाही.", "Order nahi mila."),
    (
        "Out For Delivery",
        "डिलीवरी के लिए निकला",
        "वितरणासाठी निघाले",
        "Delivery ke liye nikla",
    ),
    ("Placed", "दर्ज", "नोंद झाली", "Order mila"),
    ("Preparing", "बन रहा है", "तयार होत आहे", "Ban raha hai"),
    ("Accepted", "स्वीकृत", "स्वीकारले", "Accept hua"),
    ("Delivered", "पहुँच गया", "पोहोचले", "Pahunch gaya"),
    ("Cancelled", "रद्द", "रद्द", "Cancel hua"),
    (" hours", " घंटे", " तास", " hours"),
    (" min", " मिनट", " मिनिटे", " min"),
    (" from ", " · ", " · ", " · "),
]


def localized(kind, msg, language):
    if kind == "preview":
        msg = re.sub(
            r"· (\d{2,}) min ·",
            lambda m: (
                f"· {int(m[1])//60} hours {int(m[1])%60} min ·"
                if int(m[1]) >= 60
                else m[0]
            ),
            msg,
            count=1,
        )
    if language == "en":
        return msg
    i = {"hi": 1, "mr": 2, "hinglish": 3}[language]
    for row in phrases:
        msg = msg.replace(row[0], row[i])
    return msg
