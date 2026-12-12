"""California location validation and 6-region classification."""

from __future__ import annotations

import re
from typing import Optional

REGIONS: list[str] = [
    "Bay Area",
    "Sacramento",
    "Los Angeles",
    "San Diego",
    "Inland Empire",
    "Northern California",
]

STATEWIDE_REGION = "California (Statewide / Other)"

# Non-California US state abbreviations to reject explicitly
_NON_CA_STATES = {
    "AL", "AK", "AZ", "AR", "CO", "CT", "DE", "FL", "GA", "HI",
    "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
    "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}

_NON_CA_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "colorado", "connecticut",
    "delaware", "florida", "georgia", "hawaii", "idaho", "illinois", "indiana",
    "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts",
    "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska",
    "nevada", "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania",
    "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah",
    "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming",
    "district of columbia", "canada", "united kingdom", "ontario", "british columbia",
}

# Comprehensive city / county -> region mapping
REGION_KEYWORDS: dict[str, list[str]] = {
    "Bay Area": [
        "bay area", "san francisco", "san jose", "oakland", "berkeley", "palo alto",
        "east palo alto", "mountain view", "sunnyvale", "santa clara", "fremont",
        "hayward", "redwood city", "menlo park", "san mateo", "daly city",
        "walnut creek", "concord", "pleasanton", "livermore", "san ramon", "dublin",
        "cupertino", "campbell", "los gatos", "milpitas", "saratoga", "los altos",
        "marin", "san rafael", "novato", "mill valley", "sausalito", "larkspur",
        "napa", "sonoma", "santa rosa", "petaluma", "rohnert park", "healdsburg",
        "vallejo", "fairfield", "vacaville", "benicia", "suisun city",
        "alameda", "contra costa", "solano", "san mateo county", "santa clara county",
        "santa cruz", "watsonville", "capitola", "scotts valley",
        "burlingame", "south san francisco", "foster city", "san bruno", "millbrae",
        "san carlos", "belmont", "half moon bay", "pacifica", "brisbane",
        "san leandro", "union city", "newark", "emeryville", "albany", "piedmont",
        "castro valley", "richmond", "el cerrito", "san pablo", "hercules", "pinole",
        "martinez", "pleasant hill", "lafayette", "orinda", "moraga", "danville",
        "alamo", "antioch", "pittsburg", "brentwood", "oakley", "clayton",
        "morgan hill", "gilroy", "stanford", "silicon valley", "tri-valley",
        "east bay", "south bay", "north bay", "peninsula", "sf bay",
    ],
    "Sacramento": [
        "sacramento", "west sacramento", "elk grove", "roseville", "folsom",
        "rancho cordova", "citrus heights", "rocklin", "lincoln", "davis",
        "woodland", "auburn", "placerville", "carmichael", "fair oaks",
        "orangevale", "natomas", "arden-arcade", "antelope", "north highlands",
        "galt", "isleton", "winters", "loomis", "granite bay", "el dorado hills",
        "cameron park", "shingle springs", "diamond springs", "yuba city",
        "marysville", "live oak", "wheatland", "placer county", "yolo county",
        "el dorado county", "sutter county", "yuba county", "sacramento county",
        "sacramento metropolitan", "greater sacramento",
    ],
    "Los Angeles": [
        "los angeles", "santa monica", "pasadena", "south pasadena", "glendale",
        "burbank", "long beach", "torrance", "inglewood", "culver city",
        "beverly hills", "west hollywood", "el segundo", "hawthorne", "compton",
        "downey", "norwalk", "lakewood", "whittier", "alhambra", "monterey park",
        "arcadia", "monrovia", "azusa", "covina", "west covina", "pomona",
        "claremont", "diamond bar", "la verne", "san dimas", "glendora",
        "carson", "gardena", "redondo beach", "manhattan beach", "hermosa beach",
        "palos verdes", "rancho palos verdes", "san pedro", "wilmington",
        "palmdale", "lancaster", "santa clarita", "valencia", "newhall",
        "woodland hills", "van nuys", "sherman oaks", "encino", "northridge",
        "canoga park", "chatsworth", "reseda", "tarzana", "studio city",
        "north hollywood", "toluca lake", "calabasas", "agoura hills", "westlake village",
        "malibu", "marina del rey", "playa vista", "playa del rey", "venice",
        "vernon", "city of industry", "industry", "irwindale", "cerritos",
        "bellflower", "paramount", "south gate", "lynwood", "huntington park",
        "bell", "bell gardens", "maywood", "cudahy", "commerce", "montebello",
        "pico rivera", "santa fe springs", "la mirada", "artesia", "hawaiian gardens",
        "signal hill", "el monte", "south el monte", "rosemead", "san gabriel",
        "temple city", "duarte", "baldwin park", "la puente", "walnut",
        "rowland heights", "hacienda heights", "hollywood", "century city",
        "westwood", "brentwood, ca", "dtla", "la county",
        # Orange County & Ventura (Greater Los Angeles Metro)
        "orange county", "anaheim", "santa ana", "irvine", "newport beach",
        "costa mesa", "huntington beach", "fullerton", "orange, ca", "garden grove",
        "mission viejo", "laguna hills", "laguna niguel", "laguna beach",
        "lake forest", "tustin", "yorba linda", "brea", "buena park", "cypress",
        "fountain valley", "la habra", "placentia", "san clemente",
        "san juan capistrano", "aliso viejo", "westminster", "stanton",
        "los alamitos", "seal beach", "dana point", "rancho santa margarita",
        "la palma", "villa park", "ventura", "thousand oaks", "oxnard",
        "camarillo", "simi valley", "moorpark", "santa paula", "ojai", "fillmore",
        "greater los angeles",
    ],
    "San Diego": [
        "san diego", "chula vista", "oceanside", "escondido", "carlsbad",
        "el cajon", "vista", "san marcos", "encinitas", "national city",
        "la mesa", "santee", "poway", "la jolla", "del mar", "solana beach",
        "coronado", "imperial beach", "lemon grove", "fallbrook", "ramona",
        "alpine", "lakeside", "spring valley", "bonita", "rancho santa fe",
        "sorrento valley", "mira mesa", "rancho bernardo", "carmel valley",
        "san diego county", "north county san diego", "greater san diego",
        "grossmont", "cuyamaca",
    ],
    "Inland Empire": [
        "inland empire", "riverside", "san bernardino", "ontario", "fontana",
        "rancho cucamonga", "moreno valley", "corona", "murrieta", "temecula",
        "chino", "chino hills", "upland", "redlands", "rialto", "colton",
        "victorville", "hesperia", "apple valley", "adelanto", "barstow",
        "palm springs", "palm desert", "indio", "cathedral city", "coachella",
        "la quinta", "rancho mirage", "desert hot springs", "indian wells",
        "hemet", "perris", "menifee", "lake elsinore", "wildomar", "eastvale",
        "jurupa valley", "beaumont", "banning", "loma linda", "highland",
        "yucaipa", "montclair", "san jacinto", "norco", "grand terrace",
        "twentynine palms", "yucca valley", "big bear", "calimesa", "blythe",
        "riverside county", "san bernardino county",
    ],
    "Northern California": [
        "northern california", "norcal", "redding", "chico", "eureka", "arcata",
        "fortuna", "mckinleyville", "ukiah", "fort bragg", "willits", "red bluff",
        "corning", "anderson", "shasta lake", "yreka", "mount shasta", "weed",
        "susanville", "oroville", "paradise", "gridley", "grass valley",
        "nevada city", "truckee", "south lake tahoe", "tahoe city", "crescent city",
        "lakeport", "clearlake", "willows", "orland", "colusa", "alturas",
        "quincy", "portola", "weaverville", "downieville", "loyalton",
        "shasta county", "butte county", "humboldt county", "mendocino county",
        "siskiyou county", "tehama county", "trinity county", "del norte county",
        "lassen county", "modoc county", "plumas county", "sierra county",
        "nevada county", "lake county", "glenn county", "colusa county",
        "jackson, ca", "sonora, ca", "san andreas", "amador county",
        "calaveras county", "tuolumne county",
    ],
}

# Pre-compile regexes sorted by descending length so "West Sacramento" beats "Sacramento" etc.
_REGION_PATTERNS: list[tuple[str, re.Pattern[str]]] = []
for _region, _terms in REGION_KEYWORDS.items():
    for _term in sorted(_terms, key=len, reverse=True):
        _REGION_PATTERNS.append((_region, re.compile(rf"(?<!\w){re.escape(_term)}(?!\w)", re.IGNORECASE)))


def is_california_location(location: str, organization: str = "") -> bool:
    """Return True if the job location is strictly in California."""
    loc = (location or "").strip()
    if not loc:
        return False

    low = loc.lower()

    # Check explicit ", ST" state code patterns (e.g., "Austin, TX")
    state_codes = re.findall(r",\s*([A-Z]{2})(?:\b|\s|$|\d)", loc)
    if state_codes:
        if "CA" in state_codes:
            return True
        if any(code in _NON_CA_STATES for code in state_codes):
            return False

    # Reject explicit non-CA state/country names unless California is also stated
    if "california" not in low and not re.search(r"\bCA\b", loc):
        for non_ca in _NON_CA_STATE_NAMES:
            if re.search(rf"(?<!\w){re.escape(non_ca)}(?!\w)", low):
                return False

    # Explicit California indicator
    if "california" in low or re.search(r"(?:^|,|\s)CA(?:\b|\s|\d|$)", loc):
        return True

    # Known California city/region match (when state omitted, e.g., "San Francisco Bay Area")
    for _, pat in _REGION_PATTERNS:
        if pat.search(low):
            return True

    # Check organization for "State of California" / "County of ..." if location says Remote
    if "remote" in low and ("california" in (organization or "").lower()):
        return True

    return False


def classify_california_region(location: str, organization: str = "") -> Optional[str]:
    """Classify a job's location into one of the 6 target California regions.

    Returns None if the job is NOT in California.
    Returns one of REGIONS, or STATEWIDE_REGION for statewide/remote/Central Valley CA jobs.
    """
    if not is_california_location(location, organization):
        return None

    combined = f"{location or ''} {organization or ''}".lower()

    # Check location string first (more authoritative than employer HQ)
    loc_low = (location or "").lower()
    for region, pat in _REGION_PATTERNS:
        if pat.search(loc_low):
            return region

    # Fallback to organization name (e.g. "County of Riverside" with location "California")
    for region, pat in _REGION_PATTERNS:
        if pat.search(combined):
            return region

    return STATEWIDE_REGION
