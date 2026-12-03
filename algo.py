"""Small standard-library algorithms used by SeatDesk and its reports."""


def merge_sorted(a, b, key=lambda x: x):
    """Merge two sorted lists in one pass, preferring a when keys tie."""
    merged = []
    i = j = 0
    while i < len(a) and j < len(b):
        if key(a[i]) <= key(b[j]):
            merged.append(a[i])
            i += 1
        else:
            merged.append(b[j])
            j += 1
    merged.extend(a[i:])
    merged.extend(b[j:])
    return merged


def second_highest_fare(fares):
    largest = second = None
    for fare in fares:
        if largest is None or fare > largest:
            if fare != largest:
                second = largest
                largest = fare
        elif fare != largest and (second is None or fare > second):
            second = fare
    return second


def duplicate_bookings(bookings):
    counts = {}
    for booking in bookings:
        pair = (booking["passenger_id"], booking["trip_id"])
        counts[pair] = counts.get(pair, 0) + 1
    return sorted(pair for pair, count in counts.items() if count > 1)


def pairs_for_budget_nested(fares, budget):
    pairs = []
    comparisons = 0
    for i in range(len(fares)):
        for j in range(i + 1, len(fares)):
            comparisons += 1
            if fares[i] + fares[j] == budget:
                pairs.append((i, j))
    return pairs, comparisons


def pairs_for_budget_hashed(fares, budget):
    earlier_indices = {}
    pairs = []
    lookups = 0
    for j, fare in enumerate(fares):
        lookups += 1
        for i in earlier_indices.get(budget - fare, []):
            pairs.append((i, j))
        earlier_indices.setdefault(fare, []).append(j)
    pairs.sort()
    return pairs, lookups


def cosine_similarity(a, b):
    """Return the cosine similarity, treating a zero-length vector as no match."""
    dot = sum(x * y for x, y in zip(a, b))
    magnitude_a = sum(x * x for x in a) ** 0.5
    magnitude_b = sum(y * y for y in b) ** 0.5
    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0
    return dot / (magnitude_a * magnitude_b)
