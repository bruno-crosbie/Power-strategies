"""Station names for unit codes. Units not matched keep the name in the Elexon register."""
import re

STATION = {
    "BRGG": "Glanford Brigg", "CORB": "Corby", "FAWN": "Fawley", "FELL": "Fellside", "GYAR": "Great Yarmouth", "KLYN": "King's Lynn A", "PETEM1": "Peterborough",
    "SHOS": "Shoreham", "BAGE": "Baglan Bay", "CARR": "Carrington", "CDCL": "Cottam Development Centre", "CNQPS": "Connah's Quay", "COSO": "Coryton",
    "DAMC": "Damhead Creek", "DIDCB": "Didcot B", "DIDC": "Didcot turbines", "EECL": "Enfield", "GRAI1G": "Grain turbines", "GRAI4G": "Grain turbines", "GRAI": "Grain",
    "GRMO": "Grangemouth", "HUMR-2": "Immingham engines", "HUMR": "Immingham", "KEADGT": "Keadby turbine", "KEAD-1": "Keadby 1", "KEAD-2": "Keadby 2", "KILLPG": "Killingholme",
    "LAGA": "Langage", "LBAR-1G": "Little Barford turbine", "LBAR": "Little Barford", "MEDP": "Medway", "MRWD": "Marchwood", "PEHE": "Peterhead", "PEMB": "Pembroke", "ROCK": "Rocksavage",
    "RYHPS": "Rye House", "SCCL": "Saltend", "SEAB": "Seabank", "SHBA": "South Humber Bank", "SPLN": "Spalding", "STAY": "Staythorpe",
    "SUTB": "Sutton Bridge", "SVRP": "Severn Power", "WBURB-4": "West Burton B battery", "WBURB": "West Burton B", "WBUPS": "West Burton A", "WBUGT": "West Burton turbines",
    "DRAXX-10G": "Drax turbines", "DRAXX-12G": "Drax turbines", "DRAXX-9G": "Drax turbines", "DRAXX-5": "Drax coal", "DRAXX-6": "Drax coal", "DRAXX": "Drax biomass",
    "FIDL": "Fiddler's Ferry", "RATSGT": "Ratcliffe turbines", "RATS": "Ratcliffe", "LYNE": "Lynemouth", "MARK": "Rothes", "TSREP": "Tees Renewable Energy", "WILCT": "Wilton",
    "HEYM1": "Heysham 1", "HEYM2": "Heysham 2", "HINB": "Hinkley Point B", "HRTL": "Hartlepool", "HUNB": "Hunterston B", "SIZB": "Sizewell B", "TORN": "Torness",
    "BURGH": "Burghfield", "CHICK": "Chickerell", "COWE": "Cowes", "CROYD": "Croydon", "DERBY": "Derby", "EXETR": "Exeter", "FDUN": "Fort Dunlop", "TAYL": "Taylors Lane",
    "THRNL": "Thornhill", "VKING": "Viking", "HIRWN": "Hirwaun", "INDQ": "Indian Queens", "RUGGT": "Rugeley turbines", "SEEL": "Spalding Expansion", "MLBRK": "Millbrook",
    "CRUA": "Cruachan", "DINO": "Dinorwig", "FFES": "Ffestiniog", "FOYE": "Foyers", "ALCOA": "Alcoa engines", "BSPHM": "Bispham", "CHTRY": "Chatterley", "GOSHS": "Goose House Lane",
    "MDLWH": "Middlewich", "MORFL": "Moorfield Drive", "RAKE": "Rake Lane", "RDFRD": "Redfield Road", "RDSCR": "Red Scar", "SUDME": "Sudmeadow",
    "BLWNB": "Thornton battery", "THURB": "Thurrock battery", "COALB": "Coalburn battery", "LKSDB": "Lakeside battery", "DOLLB": "Dollymans battery", "STALB": "Immingham battery",
    "FERRB": "Ferrybridge battery", "WTGTB": "Whitegate battery", "TYLNB": "Tye Lane battery", "USKMB": "Uskmouth battery", "BLHLB": "Blackhillock battery", "KILSB": "Kilmarnock South battery",
    "WISHB": "Wishaw battery", "WHLWB": "Whitelee battery", "LIONB": "Wilton battery", "PETEM3": "Peterborough battery",
}
OWNER = {   # short forms of the current lead party
    "EP UK": "EP UK", "RWE": "RWE", "Uniper": "Uniper", "VPI": "VPI", "SSE": "SSE", "Keadby Gen": "SSE", "Medway Power": "SSE", "Drax": "Drax", "EDF": "EDF", "SCCL": "Saltend", "Baglan": "Baglan",
    "First Hydro": "First Hydro (Engie)", "River Nene": "River Nene Power", "Carrington": "Carrington Power", "Severn Power": "Severn Power", "Seabank": "Seabank Power",
    "Coryton": "Coryton Energy", "Spalding Energy": "Spalding Energy", "Rocksavage": "Rocksavage", "Marchwood": "Marchwood Power", "SUTTON BRIDGE": "Sutton Bridge Power",
    "West Burton B": "West Burton B Ltd", "ZENOBE": "Zenobe", "Zenobe": "Zenobe", "Pivoted": "EDF (Pivot Power)", "Statkraft": "Statkraft", "Alcemi": "Alcemi", "THURROCK": "Thurrock Storage",
    "Limejump": "Limejump (Shell)", "Tesla": "Tesla", "Conrad": "Conrad Energy", "Peak Gen": "PeakGen", "UK Power Reserve": "UK Power Reserve", "Whitetower": "Whitetower", "ENGIE": "Engie",
    "MGT": "MGT Teesside", "ESSO": "Esso", "Grangemouth": "Grangemouth CHP",
}
_KEYS = sorted(STATION, key=len, reverse=True)


def station(u, name=None):
    code = re.sub(r"^[A-Z0-9]_+", "", u)
    for k in _KEYS:
        if code.startswith(k):
            return STATION[k]
    n = name if isinstance(name, str) and not re.match(r"^[A-Z0-9]__?[A-Z]", name) else code
    n = re.sub(r"\s+", " ", n).strip()
    return n.title().replace("Bess", "BESS") if n.isupper() and " " in n else n


def owner(p):
    if not isinstance(p, str):
        return "not listed"
    return next((v for k, v in OWNER.items() if p.startswith(k)), re.sub(r"\s+(Limited|Ltd\.?|LTD\.?|LIMITED|plc|LLP|GmbH|Gmbh)$", "", p))
