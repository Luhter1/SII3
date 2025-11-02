from rdflib import Graph, Namespace, URIRef, Literal
from rdflib.namespace import RDFS
import re

RDF_FILE = "Family.rdf"
FAM_URI = "http://www.semanticweb.org/kapar/ontologies/2025/10/Family#"
FAM = Namespace(FAM_URI)

predicate_map = {
    # Семейные отношения
    "кто был женат на": ("hasSpouse", "both"),
    "кто жена": ("hasSpouse", "both"),
    "кто муж": ("hasSpouse", "both"),
    "кто отец": ("hasFather", "forward"),
    "кто мать": ("hasMother", "forward"),
    "кто дети": ("hasChild", "forward"),
    "кто бывший супруг": ("divorceParticipant", "both"),
    "кто бывшая жена": ("divorceParticipant", "both"),
    "кто бывший муж": ("divorceParticipant", "both"),

    # Годы событий
    "когда родился": ("birthYear", "data"),
    "когда родилась": ("birthYear", "data"),
    "когда умер": ("deathYear", "data"),
    "когда умерла": ("deathYear", "data"),
    "когда поженился": ("marriageYear", "data"),
    "когда вышла замуж": ("marriageYear", "data"),
    "когда развелся": ("divorceYear", "data"),
    "когда развелась": ("divorceYear", "data"),
}

def short_local_name(uri: URIRef) -> str:
    """Вернуть читаемую локальную часть URI"""
    s = str(uri)
    local = s.split('#')[-1] if '#' in s else s.rsplit('/', 1)[-1]
    return " ".join([w.capitalize() for w in local.replace('_', ' ').split()])

def literal_to_str(lit):
    return str(lit) if isinstance(lit, Literal) else str(lit)

def get_preferred_label(g: Graph, node: URIRef):
    """Попытаться получить читаемое имя для узла"""
    for _, _, o in g.triples((node, FAM.name, None)):
        return literal_to_str(o)
    for _, _, o in g.triples((node, RDFS.label, None)):
        return literal_to_str(o)
    for _, _, o in g.triples((node, None, None)):
        if isinstance(o, Literal):
            if o.datatype is None or 'string' in str(o.datatype).lower():
                val = literal_to_str(o).strip()
                if val:
                    return val
    return short_local_name(node)

def find_individuals_by_name(g: Graph, name: str):
    """Поиск индивидов по имени"""
    name = name.strip()
    candidates = []

    # Точное совпадение по fam:name, rdfs:label, любому string literal
    for s, p, o in g.triples((None, None, None)):
        if isinstance(o, Literal) and str(o) == name:
            candidates.append(s)

    candidates = list(dict.fromkeys(candidates))

    # Поиск по URI (если literal не найден)
    if not candidates:
        normalized = re.sub(r'\s+', ' ', name).strip().lower().replace(' ', '_')
        for s, _, _ in g.triples((None, None, None)):
            if isinstance(s, URIRef):
                local = short_local_name(s).lower()
                slug = str(s).rsplit('#', 1)[-1].lower()
                if normalized == local or normalized == slug:
                    candidates.append(s)
        candidates = list(dict.fromkeys(candidates))
    return candidates

def query_related(g: Graph, predicate_local: str, targets, direction="both"):
    """Выполнить логические запросы (включая спец. обработку разводов)"""
    res = {}
    pred = URIRef(FAM_URI + predicate_local)

    for t in targets:
        found = set()

        # Развод
        if predicate_local == "divorceParticipant":
            results = []
            for divorce_obj in g.subjects(FAM.divorceParticipant, t):
                # divorce_obj — это индивид типа Divorce
                year = None
                for _, _, y in g.triples((divorce_obj, FAM.divorceYear, None)):
                    year = literal_to_str(y)
                # Найдём второго участника
                for _, _, participant in g.triples((divorce_obj, FAM.divorceParticipant, None)):
                    if participant != t:
                        results.append((participant, year))
            res[t] = results
            continue

        # Data property
        if direction == "data":
            for s, p, o in g.triples((t, pred, None)):
                if isinstance(o, Literal):
                    found.add(o)
        # Object property
        if direction in ("forward", "both"):
            for s, p, o in g.triples((t, pred, None)):
                if isinstance(o, URIRef):
                    found.add(o)
        if direction in ("backward", "both"):
            for s, p, o in g.triples((None, pred, t)):
                if isinstance(s, URIRef):
                    found.add(s)
        res[t] = list(found)
    return res


# Обработка запроса
def process_query(g: Graph, user_input: str):
    ui = user_input.strip().lower()
    for phrase, (prop, direction) in predicate_map.items():
        if phrase in ui:
            idx = user_input.lower().find(phrase)
            name_raw = user_input[idx + len(phrase):].strip()

            if not name_raw:
                return "Пожалуйста, укажите имя после запроса."

            targets = find_individuals_by_name(g, name_raw)
            if not targets:
                return f"Не найдено индивидов с именем '{name_raw}' в онтологии."

            related = query_related(g, prop, targets, direction=direction)

            parts = []
            for t, values in related.items():
                target_label = get_preferred_label(g, t)
                if not values:
                    parts.append(f"Для '{target_label}' не найдено данных по '{prop}'.")
                    continue

                # Обработка data property
                if direction == "data":
                    year_vals = [literal_to_str(v) for v in values]
                    if prop == "birthYear":
                        parts.append(f"{target_label} родился(а) в {', '.join(year_vals)} году.")
                    elif prop == "deathYear":
                        parts.append(f"{target_label} умер(ла) в {', '.join(year_vals)} году.")
                    elif prop == "marriageYear":
                        parts.append(f"{target_label} вступил(а) в брак в {', '.join(year_vals)} году.")
                    elif prop == "divorceYear":
                        parts.append(f"{target_label} развёлся(лась) в {', '.join(year_vals)} году.")
                    else:
                        parts.append(f"{prop} {target_label}: {', '.join(year_vals)}")

                # Обработка разводов
                elif prop == "divorceParticipant":
                    formatted = []
                    for participant, year in values:
                        pname = get_preferred_label(g, participant)
                        if year:
                            formatted.append(f"{pname} (развод {year})")
                        else:
                            formatted.append(pname)
                    parts.append(f"Бывшие супруги {target_label}: {', '.join(formatted)}")

                # Обработка object property
                else:
                    names = [get_preferred_label(g, p) for p in values]
                    if prop == "hasSpouse":
                        parts.append(f"Супруг(а) {target_label}: {', '.join(names)}")
                    elif prop == "hasFather":
                        parts.append(f"Отец {target_label}: {', '.join(names)}")
                    elif prop == "hasMother":
                        parts.append(f"Мать {target_label}: {', '.join(names)}")
                    elif prop == "hasChild":
                        parts.append(f"Дети {target_label}: {', '.join(names)}")
                    else:
                        parts.append(f"{target_label} -> {prop}: {', '.join(names)}")
            return "\n".join(parts)
    return "Извини, я не понимаю запрос. Используй формат: 'Кто отец <Имя Фамилия>' или похожие."

# Главная функция
def main():
    g = Graph()
    g.parse(RDF_FILE, format="xml")
    print("Примеры запросов:")
    print(" - Кто отец Алексей Петров")
    print(" - Кто дети Alexey Petrov")
    print(" - Кто бывший супруг Marina Petrova")
    print(" - Когда родился Artem Petrov")
    print(" - Когда развелся Denis Orlov\n")

    while True:
        try:
            user_input = input("Введите запрос (или 'выход'): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nВыход.")
            break
        if not user_input:
            continue
        if user_input.lower() in ("выход", "exit", "quit"):
            print("Выход из программы.")
            break
        print(process_query(g, user_input))

if __name__ == "__main__":
    main()
