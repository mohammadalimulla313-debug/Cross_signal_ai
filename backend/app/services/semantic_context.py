"""Local concept retrieval. Never translate or rewrite persisted evidence."""
from collections import Counter
from dataclasses import dataclass
import math
import re
from unicodedata import normalize

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Canonical terms represent actions or subjects. Generic actions are not anchors.
_GROUPS = """
pay pays paid paying payment payments remit transfer deposit send भेजो भेजें भेजना भुगतान जमा भरें देना दो bhejo bhejein bhejen jama jamaa jamao bharo चुकाएं चुकाना चुकाओ भेजिए भेजे bhejna bhejiye bheje bhugtan bhugtaan chukao
fee fees charge charges surcharge cost advance security शुल्क फीस मूल्य रकम kharcha shulk चार्ज
verify verification verified validate validation authenticate check checking जांच जाँच सत्यापन पुष्टि jaanch janch satyapan सत्यापित वेरीफाई pushti
identity पहचान पहचानपत्र kyc id pehchan
share sharing provide reveal disclose बताओ बताएं बताइए साझा दिखाओ batao batayein शेयर dikhana dikhao
install installation download डाउनलोड लगाओ installing installed इंस्टॉल इन्स्टाल
approve approval accept authorise authorize अनुमति मंजूर स्वीकार
refund reversal reverse reimbursement return वापसी वापस रिफंड vaapas wapas refundable लौटाना लौटाएंगे रिफण्ड vapsi wapsi
unlock unblock reactivate restore release activate activation चालू खोलें खोलो
block blocked suspended freeze रोक बंद रद्द band
profit returns yield earnings gains लाभ कमाई मुनाफा munafa kamai
guarantee guaranteed fixed assured पक्का निश्चित pakka
loan loans credit ऋण कर्ज लोन karz कर्ज़ karja
insurance बीमा bima beema बिमा
grant subsidy rebate allowance stipend benefit अनुदान सब्सिडी सहायता
job jobs hiring hire recruitment placement work employment नौकरी काम भर्ती naukri kaam nokri
training internship trainee apprenticeship प्रशिक्षण ट्रेनिंग
uniform clothing outfit garments कपड़े वर्दी vardi vardee
licence license permit pass badge पास
vehicle car गाड़ी वाहन gaadi gadi
property land plot जमीन भूमि zameen
document papers documents paperwork प्रमाणपत्र दस्तावेज
certificate certification प्रमाण सर्टिफिकेट
parcel shipment consignment package courier delivery डाक पार्सल सामान
tax duty कर टैक्स
fine penalty जुर्माना जुर्माने jurmana चालान challan
police officer पुलिस अधिकारी
court tribunal अदालत कोर्ट
complaint dispute claim शिकायत विवाद shikayat
arrest detention custody गिरफ्तारी गिरफ्तार गिरफ़्तारी giraftar
hearing सुनवाई
legal justice कानूनी
school college university campus विद्यालय स्कूल कॉलेज
student students विद्यार्थी छात्र छात्रों
exam examination परीक्षा
study education course tuition पढ़ाई शिक्षा
hospital medical healthcare अस्पताल इलाज
electricity power बिजली bijli
electric motor मशीन machine
mobile cellphone phone मोबाइल फोन
computer laptop कंप्यूटर
screen display स्क्रीन screenshare
remote दूरस्थ remotely रिमोट
camera webcam कैमरा
photo photos picture image फोटो तस्वीर
fingerprint thumbprint biometric अंगूठा अंगूठे
travel trip journey यात्रा सफर
rail railways railway train metro रेल मेट्रो ट्रेन
ticket tickets टिकट
airport airside हवाईअड्डा
station स्टेशन
driver चालक
vehiclehire taxi cab टैक्सी
rent rental rentals किराया किराये kiraya kiraaya
order purchase buy bought buying खरीद खरीदें खरीदो kharido
merchant vendor seller दुकानदार
invest investing investment निवेश nivesh
bank banking बैंक
account accounts खाता खाते khata
money amount cash धन नकद paisa paise पैसे पैसा राशि
notification notice alert reminder सूचना संदेश
password passcode otp ओटीपी
reward bonus prize इनाम पुरस्कार
registration register पंजीकरण पंजीयन रजिस्ट्रेशन
application form आवेदन
urgent immediately today now अभी आज तुरंत aaj abhi
deadline expiry expires समाप्त
online digital ऑनलाइन
free मुफ्त निःशुल्क
government सरकारी सरकार
agriculture farm farmer किसान कृषि
crop crops फसल फसलों
water पानी जल
gold सोना सोने
food भोजन खाना
business company व्यापार व्यवसाय
address पता पते
service services सेवा
locker लॉकर
key चाबी
fuel petrol gas गैस
bill invoice बिल
damage damaged broken loss नुकसान
customs clearance सीमा-शुल्क कस्टम कस्टम्स
scholarship छात्रवृत्ति वजीफा
interview साक्षात्कार इंटरव्यू
salary wages payroll वेतन तनख्वाह
equipment उपकरण kit tools औजार किट
joining onboarding induction enrolment enrol enrollment जॉइनिंग प्रवेश
processing handling प्रक्रिया प्रोसेसिंग
collateral guarantee-deposit जमानत गिरवी
sanction sanctioned disbursement payout disbursal मंजूरी वितरण
scan scanning स्कैन
qr क्यूआर
pension retirement pensioner पेंशन
worker agent recruiter caller executive representative बोलनेवाला
receipt screenshot proof रसीद स्क्रीनशॉट saboot
wallet बटुआ वॉलेट
withdraw withdrawal withdrawals cashout निकासी निकालना निकालें nikaalo nikalo
cancel cancellation revoke रद्दीकरण निरस्त
control permission permissions नियंत्रण अनुमति
inspection inspect जांचकर्ता निरीक्षण
visa वीजा वीज़ा
subscription renewal renew सदस्यता नवीनीकरण
recharge prepaid रिचार्ज
commission brokerage कमीशन
""".strip()
ALIASES = {word: line.split()[0] for line in _GROUPS.splitlines() for word in line.split()}
ACTIONS = set("pay fee verify share install approve refund unlock block invest guarantee fine arrest scan".split())
GENERIC = set("""account bank mobile notification card money urgent payment identity password message
service support customer parcel login access help contact delivery security details update information
requires required document official address scheduled tomorrow package arriving shipment order track
tracking review activity device message profile settings purchases recent account identity alert
request required pending link team new recent detected official complete confirm order address online
transaction app account balance code call number time click please receive received send otp payment
upi bank verification today immediately valid expiry deadline your now service free requested merchant
worker asked asking asks told requested said says instructed wanted received got called regarding
kindly reply follow visit secure safety protect prevent unauthorised unauthorized activity suspicious
link below successful success credited debited processed completed shipped delivered expected dispatched
consignment shipment status placed arrives arriving login sign suspicious attempt someone sent
करना होगा मुझे कहा बोला मांगा करें करने किया दें देना मुझे उसने उन्होंने आपसे मुझसे
कृपया आपका आपकी आपके का की के में को पर है हैं लिए यह से एक और गया गई करें कर भी नहीं
hai hain ko ki ke ka se mein me par pe liye bhi aur ek kar karo karne hoga karna padega karein
aap apna apne aapka mera meri chahiye tha thi gaya diya bola kaha nahi""".split()) | ACTIONS
_SAFETY = re.compile(r"\b(?:never|avoid|not|don['’]t|nahi|beware|otp|pin|passcode|one.time password)\b|मत\s|नहीं|सावधान|ओटीपी", re.I)

# A common action alone is not distinctive. These object/action combinations
# describe the same instruction even when one witness describes its purpose.
_INTENTS = {
    "remote control": ({"remote", "screen"}, {"install", "share"}),
    "refund QR": ({"qr", "refund"}, {"scan", "approve"}),
    "advance fee": ({"fee"}, {"pay", "refund", "unlock"}),
    "arrest threat": ({"arrest"}, {"pay", "fine"}),
    "investment pitch": ({"profit"}, {"invest", "guarantee"}),
    "payment receipt": ({"receipt"}, {"pay", "share"}),
    "withdrawal fee": ({"withdraw"}, {"pay", "fee", "unlock"}),
    "remote access": ({"remote", "control"}, {"install", "approve", "share"}),
}

# Different steps of the same request require distinctive common subject matter.
_STEPS = (
    ({"fee", "pay"}, {"share", "verify"}, "payment and proof"),
    ({"install", "scan"}, {"approve", "share"}, "software and authorization"),
    ({"invest", "guarantee"}, {"unlock", "pay"}, "investment and release"),
)


@dataclass(frozen=True)
class Context:
    tokens: frozenset
    anchors: frozenset
    caution: bool
    intents: frozenset


def contexts(texts, excluded):
    """Count document support once. Keep neutral terms out of the corroborating set."""
    documents = []
    for text, blocked in zip(texts, excluded, strict=True):
        clean = normalize("NFKC", text).casefold().replace("\u200d", "").replace("\u200c", "")
        terms = re.findall(r"[a-z]+|[\u0900-\u0963]+", clean)
        tokens = frozenset(ALIASES.get(t, t) for t in terms
                           if t not in blocked and t not in ENGLISH_STOP_WORDS
                           and (len(t) >= 3 or t in ALIASES))
        intents = frozenset(name for name, (objects, verbs) in _INTENTS.items()
                            if objects <= tokens and verbs & tokens)
        documents.append((tokens, bool(_SAFETY.search(clean)) or "password" in tokens, intents))
    counts = Counter(t for tokens, _, _ in documents for t in tokens)
    # Do not discard vocabulary shared by two small groups in a tiny workspace.
    limit = max(5, len(texts) * .1)
    return [Context(tokens, frozenset(t for t in tokens-GENERIC if counts[t] <= limit), warning, intents)
            for tokens, warning, intents in documents]


def compare(a, b):
    """Retrieve on topical overlap. Accept only with separate action and specificity checks."""
    anchors = a.anchors & b.anchors
    common = a.tokens & b.tokens
    actions = common & ACTIONS
    intents = a.intents & b.intents
    if len(anchors) < 2 and not (anchors and intents):
        return bool(anchors and len(actions) >= 2), "", 0.0, False
    if a.caution or b.caution:
        return True, "", 0.0, False
    for intent in sorted(intents):
        objects, _ = _INTENTS[intent]
        extra = anchors - objects
        # Require an independent subject beyond the instruction itself.
        if len(extra) >= 2 or (extra and len(objects) >= 2):
            # Containment allows a short instruction within a longer narrative.
            left = (a.anchors - objects) | a.intents
            right = (b.anchors - objects) | b.intents
            coverage = len(left & right) / min(len(left), len(right))
            if coverage >= 2/3:
                return True, f"Shared instruction ({intent}) and context " + ", ".join(sorted(extra)), coverage, True
    if len(anchors) >= 3 and (a.intents or b.intents):
        for first, second, description in _STEPS:
            if ((a.tokens & first and b.tokens & second) or (b.tokens & first and a.tokens & second)):
                coverage = len(anchors) / math.sqrt(len(a.anchors) * len(b.anchors))
                if coverage >= 2/3:
                    return True, f"Complementary {description} with shared terms " + ", ".join(sorted(anchors)), coverage, True
    if not actions or len(anchors) < 2:
        return True, "", 0.0, False
    # Binary cosine in the content subspace. One topical word cannot supply two votes.
    x, y = a.anchors | (a.tokens & ACTIONS), b.anchors | (b.tokens & ACTIONS)
    score = len(x & y) / math.sqrt(len(x)*len(y))
    if score < .5 or (len(anchors) == 2 and len(actions) == 1 and len(common) < 4):
        return True, "", 0.0, False
    reason = "Shared contextual terms " + ", ".join(sorted(anchors)[:6])
    reason += " with matching actions " + ", ".join(sorted(actions))
    return True, reason, score, False
