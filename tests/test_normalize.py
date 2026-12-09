"""normalize_plant_code (build.py): oval health marks of every European country, as printed on packs and in official
recall notices, read into the plant keys of the graph. v8 keys keep their place (the first key is the search prefix);
v9 adds the European forms (EC suffix optional, several marks per string, glued codes, GB/UK and EL/GR, words that
look like country codes) and stops reading Polish or Spanish numbers as French ones. A mark printed in several parts
also gives its key without inner dashes ('UK-KU-006' then 'UK-KU006'): Open Food Facts holds both spellings."""
import pytest

from build import normalize_plant_code


CASES = [
    # v8 behaviour, unchanged (first key is what the app's search uses)
    ("FR 25.155.001 CE", ["FR-25-155-001"]),
    ("fr 56.094.004 ec", ["FR-56-094-004"]),
    ("FR 2A.004.001 CE", ["FR-2A-004-001"]),
    ("EMB 47091A", ["EMB-47091A"]),
    ("25.155.001", ["FR-25-155-001"]),  # bare French number, no FR: still French
    ("pl 12.345.678 we", ["PL-12-345-678", "PL-12345678"]),  # v8 read FR-12-345-678
    ("emb 47.091a", []),  # v8 already missed this one (dot inside the EMB code): left as is
    ("ES 26.01038/SO CE", ["ES-26-01038-SO", "ES-2601038SO"]),
    ("DE BY 12345 EG", ["DE-BY-12345", "DE-BY12345"]),
    ("be b 122 eg/ce", ["BE-B-122-EG", "BE-B-122", "BE-B122"]),
    ("", []),
    ("aucune", []),
    ("marques de salubrités commençant par fr 56.xxx.xxx", []),
    ("lot de 12345 pièces", []),
    # German
    ("DE NW-10234 EG", ["DE-NW-10234", "DE-NW10234"]),
    ("DE-BY-12345-EG", ["DE-BY-12345", "DE-BY12345"]),
    ("DE BY12345 EG", ["DE-BY12345"]),
    ("de - ni34000 - eg", ["DE-NI34000"]),
    ("DE SN-EV 1600 EG", ["DE-SN-EV-1600", "DE-SNEV1600"]),
    ("Identitätskennzeichen: DE BY 12345 EG", ["DE-BY-12345", "DE-BY12345"]),
    ("DE BY 12345 EG, DE NW 20345 EG", ["DE-BY-12345", "DE-BY12345", "DE-NW-20345", "DE-NW20345"]),
    ("DE BY 12345", ["DE-BY-12345", "DE-BY12345"]),
    # Austrian
    ("AT 12345 EG", ["AT-12345"]),
    ("AT-40141-EG", ["AT-40141"]),
    ("AT 12345", ["AT-12345"]),
    # UK (EC suffix before Brexit, none after; GB written instead of UK)
    ("UK AB123 EC", ["UK-AB123", "GB-AB123"]),
    ("UK AB123", ["UK-AB123", "GB-AB123"]),
    ("gb ga 065", ["GB-GA-065", "GB-GA065", "UK-GA-065", "UK-GA065"]),
    ("gbbb027", ["GB-BB027", "UK-BB027"]),
    # Italian
    ("IT 1234 L CE", ["IT-1234-L", "IT-1234L"]),
    ("it 01 698 ce", ["IT-01-698", "IT-01698"]),
    ("ce it 0944", ["IT-0944"]),
    # Spanish
    ("ES 10.12345/M CE", ["ES-10-12345-M", "ES-1012345M"]),
    ("es 10.01760/za", ["ES-10-01760-ZA", "ES-1001760ZA"]),
    ("ES 10.12345/SE CE", ["ES-10-12345-SE", "ES-1012345SE"]),
    ("26.01038/SO", ["ES-26-01038-SO"]),
    ("RGSEAA 40.012345/B", ["ES-40-012345-B"]),  # v8 read FR-40-012-345
    # Polish (WE suffix, often glued)
    ("PL 12345678 WE", ["PL-12345678"]),
    ("pl22050601ue", ["PL-22050601"]),
    ("a: pl30225901 / b: pl30105903 / c:pl30055912", ["PL-30225901", "PL-30105903", "PL-30055912"]),
    # Belgian, Dutch, Irish, Swiss, EFTA, Greek
    ("BE B123 EG", ["BE-B123"]),
    ("be m 351 f eg", ["BE-M-351-F", "BE-M351F"]),
    ("NL 123 EG", ["NL-123"]),
    ("NL Z-3018 EG", ["NL-Z-3018", "NL-Z3018"]),
    ("nl 6177", ["NL-6177"]),
    ("ie 1811 eec", ["IE-1811"]),
    ("IE1867EU", ["IE-1867"]),  # real FSAI marks
    ("IE DN0023 EC.", ["IE-DN0023"]),
    ("DK260EF", ["DK-260"]),  # real FVST marks
    ("DK7003 eft", ["DK-7003"]),
    ("IE 4008 EC, is IE 4008 EC.", ["IE-4008"]),  # "is" is a word here, not Iceland
    ("DE BE 10001 EG", ["DE-BE-10001", "DE-BE10001"]),  # Berlin, not Belgium
    ("BAPAO BEEF", []),  # product names typed in the mark field (Mattilsynet)
    ("CH 2410", ["CH-2410"]),
    ("is a973 efta", ["IS-A973"]),
    ("EL 50-02 EK", ["EL-50-02", "EL-5002", "GR-50-02", "GR-5002"]),
    ("GR 50.02 ΕΚ", ["GR-50-02", "GR-5002", "EL-50-02", "EL-5002"]),  # Greek suffix letters
    ("BG 1234 ЕО", ["BG-1234"]),  # Cyrillic suffix letters
    ("MT 123 KE", ["MT-123"]),
    # foreign mark inside a French or German sentence
    ("produit en Allemagne, DE BY 12345 EG", ["DE-BY-12345", "DE-BY12345"]),
    ("hergestellt in Italien (IT 1234 L CE)", ["IT-1234-L", "IT-1234L"]),
    # French mark next to an EU one
    ("FR 25.155.001 CE / DE BY 12345 EG", ["FR-25-155-001", "DE-BY-12345", "DE-BY12345"]),
    # north-south-east collector (12/2026): Italian short and glued prints, real examples from salute.gov.it notices
    ("IT Q8C3N", ["IT-Q8C3N"]),  # register code, no suffix, fills the field
    ("UE IT 17", ["IT-17"]),  # short number after UE IT
    ("UE IT A0J1T", ["IT-A0J1T"]),
    ("CE IT F7V1N", ["IT-F7V1N"]),
    ("ITK034XUE", ["IT-K034X"]),  # glued, UE at the end
    ("UE IT39OV", ["IT-39OV"]),
    ("UE IT 1044 LOA", ["IT-1044-LOA", "IT-1044LOA"]),  # 3-letter activity code kept (graph IT-1044-LOA)
    ("UE IT 467 CDM", ["IT-467-CDM", "IT-467CDM"]),
    ("ITALIA 42/012 CEE", ["IT-42-012", "IT-42012"]),  # pre-2004 oval
    ("UE IT 11 27", ["IT-11-27", "IT-1127"]),  # graph spells it IT-1127
    ("UE IT 9 46 L", ["IT-9-46-L", "IT-946L"]),
    ("IT N2R 69 UE", ["IT-N2R-69", "IT-N2R69"]),
    ("UE IT 370 L", ["IT-370-L", "IT-370L"]),
    ("It 2 packs recalled", []),  # English sentence, not a mark
    ("Size: it 12 months", []),
    ("U150011NA000164", []),  # regional 852/2004 registration, not an oval mark
    # letters and digits printed apart: the graph key without inner dashes follows
    ("UK KU 006 EC", ["UK-KU-006", "UK-KU006", "GB-KU-006", "GB-KU006"]),
    ("IE DN 0012 EC", ["IE-DN-0012", "IE-DN0012"]),
    ("IE-DN 0012-EC", ["IE-DN-0012", "IE-DN0012"]),
    ("DK M 198 EF", ["DK-M-198", "DK-M198"]),
    # Polish veterinary number without PL: never French
    ("WNI 12190301", ["PL-12190301"]),
    ("WNI: 08125901", ["PL-08125901"]),
    ("weterynaryjny numer identyfikacyjny 14261338", ["PL-14261338"]),
    ("WNI PL 04037108", ["PL-04037108"]),
    ("PL 1219 0301 WE", ["PL-1219-0301", "PL-12190301"]),  # always 8 digits: groups joined
    # Greek capitals inside the number, Norwegian and Icelandic suffixes
    ("GR 02-ΚΝ-07", ["GR-02-KN-07", "GR-02KN07", "EL-02-KN-07", "EL-02KN07"]),
    ("NO 1234 EØS", ["NO-1234"]),
    ("NO M-1234 EØS", ["NO-M-1234", "NO-M1234"]),
    ("IS 123 EES", ["IS-123"]),
    ("FINNSNES", []),  # Norwegian place name, no digit
    # German letters printed apart or glued: both spellings, the graph holds DE-EV1364 next to DE-EV-1279
    ("DE EV 1364 EG", ["DE-EV-1364", "DE-EV1364"]),
    ("DE EV1364 EG", ["DE-EV1364"]),
]


@pytest.mark.parametrize("raw,want", CASES)
def test_normalize_plant_code(raw, want):
    assert [k for k, _, _ in normalize_plant_code(raw)] == want
