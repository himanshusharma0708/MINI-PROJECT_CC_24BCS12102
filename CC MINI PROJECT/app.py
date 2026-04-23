from flask import Flask, render_template, request, jsonify
import heapq
import math

app = Flask(__name__)

# ===================== COORDINATES =====================
location_coords = {
    'Chandigarh University': [30.7697, 76.5759], 'Kharar Bus Stand': [30.7441, 76.6508],
    'Airport Road': [30.6655, 76.7401], 'Gharuan Village': [30.7751, 76.5501],
    'Landran Chowk': [30.6851, 76.6501], 'Sector 43 ISBT': [30.7125, 76.7411],
    'Sector 17 Center': [30.7390, 76.7828]
}

# ===================== DISTANCE =====================
def distance(a, b):
    lat1, lon1 = location_coords[a]
    lat2, lon2 = location_coords[b]
    return math.sqrt((lat1 - lat2)**2 + (lon1 - lon2)**2) * 111

# ===================== GRAPH =====================
def build_graph():
    graph = {node: {} for node in location_coords}
    
    # FIX: Explicitly define real road connections instead of a distance radius.
    # This completely stops bizarre detours like Airport -> Sec 43 -> CU.
    # FIX: Corrected graph topology. Gharuan is sequentially AFTER Chandigarh 
    # University on the highway, so we remove the direct Kharar -> Gharuan edge.
    valid_roads = [
        ('Airport Road', 'Landran Chowk'),
        ('Landran Chowk', 'Kharar Bus Stand'),
        ('Kharar Bus Stand', 'Chandigarh University'),
        ('Sector 43 ISBT', 'Kharar Bus Stand'),
        ('Sector 43 ISBT', 'Sector 17 Center'),
        ('Chandigarh University', 'Gharuan Village'), # FIX: Gharuan connects to CU, not Kharar!
        ('Airport Road', 'Sector 43 ISBT') 
        ]

    for a, b in valid_roads:
        d = int(distance(a, b))
        graph[a][b] = d
        graph[b][a] = d

    return graph

city_graph = build_graph()
# ===================== DIJKSTRA (SHORTEST PATH) =====================
def dijkstra(graph, start, end):
    queue = [(0, start, [start])]
    visited = {}

    while queue:
        cost, node, path = heapq.heappop(queue)

        if node in visited and visited[node] <= cost:
            continue

        visited[node] = cost

        if node == end:
            return {'path': path, 'cost': cost}

        for neighbor, weight in graph[node].items():

            # 🚫 No loops
            if neighbor in path:
                continue

            # 🚫 NO BACKWARD MOVEMENT
            if distance(neighbor, end) >= distance(node, end):
                continue

            heapq.heappush(queue, (cost + weight, neighbor, path + [neighbor]))

    return None

# ===================== INTERNAL DIJKSTRA FOR YEN'S ALGORITHM =====================
# This is a clean, standard Dijkstra used ONLY inside Yen's algorithm.
# It respects forbidden nodes/edges passed by Yen's but has NO greedy heuristics,
# allowing it to explore all valid paths for genuine alternatives.
def _dijkstra_yen(graph, start, end, forbidden_nodes=None, forbidden_edges=None):
    if forbidden_nodes is None:
        forbidden_nodes = set()
    if forbidden_edges is None:
        forbidden_edges = set()

    # counter used as tiebreaker so paths (lists) are never compared directly
    counter = 0
    queue = [(0, counter, start, [start])]
    visited = set()

    while queue:
        cost, _, node, path = heapq.heappop(queue)

        if node in visited:
            continue
        visited.add(node)

        if node == end:
            return {'path': path, 'cost': cost}

        for neighbor, weight in graph[node].items():
            if neighbor in visited:
                continue
            if neighbor in path:                          # no cycles
                continue
            if neighbor in forbidden_nodes and neighbor != end:
                continue
            if (node, neighbor) in forbidden_edges:
                continue

            counter += 1
            heapq.heappush(queue, (cost + weight, counter, neighbor, path + [neighbor]))

    return None

# ===================== YEN'S K-SHORTEST PATHS (CLEAN ALTERNATIVES) =====================
def get_alternatives(graph, shortest, start, end, max_alt=3):
    """
    Yen's K-Shortest Paths Algorithm.

    How it works:
    - For each already-found path, it tries every intermediate node (spur node).
    - At each spur node it blocks:
        (a) edges used by previously found paths that share the same prefix — forces a
            genuinely different turn.
        (b) all nodes already in the prefix — prevents any back-tracking or loops.
    - Runs the internal Dijkstra from the spur node to the destination with those
      constraints and stitches the prefix + spur result into a full candidate path.
    - Keeps the best (lowest-cost) unique candidates in a min-heap and accepts them
      one by one until max_alt alternatives are collected.

    This guarantees:
    - No backward movement / spirals.
    - No repeated nodes (no loops).
    - True optimality among alternatives — each is the shortest path that is
      meaningfully different from the ones already found.
    """

    A = [shortest]           # confirmed paths (index 0 = the original shortest)
    B = []                   # min-heap of candidate paths: (cost, unique_id, path_dict)
    uid = 0                  # tiebreaker so heap never compares dicts

    for k in range(max_alt):
        prev_path = A[k]['path']

        # Try every node except the very last as a spur node
        for i in range(len(prev_path) - 1):
            spur_node  = prev_path[i]
            root_path  = prev_path[:i + 1]   # path from start up to spur_node

            forbidden_edges = set()
            forbidden_nodes = set()

            # Block edges: for every confirmed path that shares the same root,
            # forbid the next edge so we are forced to take a different turn here.
            for confirmed in A:
                cp = confirmed['path']
                if len(cp) > i and cp[:i + 1] == root_path:
                    if i + 1 < len(cp):
                        forbidden_edges.add((cp[i], cp[i + 1]))

            # Block nodes: every node already in the root (except spur_node itself)
            # so the spur path cannot loop back through them.
            for node in root_path[:-1]:
                forbidden_nodes.add(node)

            # Find the best path from spur_node to end under the above constraints
            spur_result = _dijkstra_yen(graph, spur_node, end,
                                        forbidden_nodes, forbidden_edges)

            if not spur_result:
                continue

            # Stitch: root_path (without spur_node duplicate) + spur path
            full_path = root_path[:-1] + spur_result['path']

            # Reject duplicates (already in confirmed or candidate heap)
            confirmed_paths = [p['path'] for p in A]
            candidate_paths = [info['path'] for _, _, info in B]
            if full_path in confirmed_paths or full_path in candidate_paths:
                continue

            # Compute total cost of the full stitched path
            total_cost = 0
            valid = True
            for j in range(len(full_path) - 1):
                u, v = full_path[j], full_path[j + 1]
                if v in graph[u]:
                    total_cost += graph[u][v]
                else:
                    valid = False
                    break

            if not valid:
                continue

            uid += 1
            heapq.heappush(B, (total_cost, uid, {'path': full_path, 'cost': total_cost}))

        if not B:
            break   # no more alternatives exist for this source-destination pair

        # Accept the cheapest candidate as the next confirmed alternative
        _, _, best = heapq.heappop(B)
        A.append(best)

    return A[1:]   # strip the original shortest path; return only alternatives

# ===================== ROUTES =====================
@app.route('/')
def home():
    return render_template(
        'index.html',
        locations=sorted(location_coords.keys()),
        coords=location_coords
    )

@app.route('/get_routes', methods=['POST'])
def get_routes():
    data = request.get_json()

    shortest = dijkstra(city_graph, data['source'], data['destination'])

    if not shortest:
        return jsonify({'error': 'No route found'}), 404

    # Back to 3 alternatives
    alternatives = get_alternatives(city_graph, shortest, data['source'], data['destination'], max_alt=3)

    shortest['coords'] = [location_coords[n] for n in shortest['path']]
    for alt in alternatives:
        alt['coords'] = [location_coords[n] for n in alt['path']]

    return jsonify({
        'shortest_route': shortest,
        'alternatives': alternatives
    })

if __name__ == '__main__':
    app.run(debug=True)