// Initialize Map
const map = L.map('map').setView([30.7333, 76.7794], 12);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png').addTo(map);

// Tracking Arrays
let mapLines = [];
let uiCards = [];

// Distinct Colors for the Alternatives
const altColors = ['#2e7d32', '#1976d2', '#ef6c00', '#7b1fa2', '#fbc02d'];

// Place Map Markers from the data passed by HTML
for (const [name, pos] of Object.entries(locationCoords)) {
    L.circleMarker(pos, { 
        radius: 5, color: '#333', fillColor: '#fff', fillOpacity: 1, weight: 2 
    }).addTo(map).bindPopup(name);
}

// Function to handle clicking a card
function activateRoute(index) {
    // Fade everything out
    mapLines.forEach(line => line.setStyle({ opacity: 0.2, weight: 4 }));
    uiCards.forEach(card => card.classList.remove('active-card'));

    // Highlight ONLY the selected one
    mapLines[index].setStyle({ opacity: 1, weight: 8 });
    mapLines[index].bringToFront();
    uiCards[index].classList.add('active-card');

    // Zoom the map to fit the clicked line
    map.fitBounds(mapLines[index].getBounds(), { padding: [50, 50] });
}

// NEW FUNCTION: Fetch Real Road Curves from OSRM API
async function getRoadGeometry(coords) {
    // OSRM API requires coordinates in [Longitude, Latitude] format
    const coordString = coords.map(c => `${c[1]},${c[0]}`).join(';');
    const url = `https://router.project-osrm.org/route/v1/driving/${coordString}?overview=full&geometries=geojson`;

    try {
        const response = await fetch(url);
        const data = await response.json();
        if (data.routes && data.routes[0]) {
            // Convert GeoJSON [Lon, Lat] back to Leaflet [Lat, Lon]
            return data.routes[0].geometry.coordinates.map(c => [c[1], c[0]]);
        }
    } catch (error) {
        console.warn("OSRM API failed. Falling back to straight lines.");
    }
    return coords; // Fallback to straight lines if there's no internet
}

// Main API Function
async function calculateAllRoutes() {
    const source = document.getElementById('source').value;
    const destination = document.getElementById('destination').value;
    const routeList = document.getElementById('routeList');

    if (source === destination) return alert("Select different locations!");

    routeList.innerHTML = '<i>Searching network & fetching road geometries... (this takes a second)</i>';

    // Clear Old Data
    mapLines.forEach(line => map.removeLayer(line));
    mapLines = [];
    uiCards = [];
    routeList.innerHTML = ''; 

    try {
        const response = await fetch('/get_routes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source, destination })
        });
        const data = await response.json();
        
        if (!response.ok) return alert(data.error);

        routeList.innerHTML = '<h3 style="margin-top: 15px;">Available Routes:</h3>';

        // 1. Process Fastest Route (Index 0)
        const mainRoadCoords = await getRoadGeometry(data.shortest_route.coords);
        const mainLine = L.polyline(mainRoadCoords, { color: '#d32f2f', weight: 8, opacity: 1 }).addTo(map);
        mapLines.push(mainLine);

        const mainCard = document.createElement('div');
        mainCard.className = 'route-card active-card';
        mainCard.style.border = '2px solid #d32f2f';
        mainCard.style.background = '#fff5f5';
        mainCard.innerHTML = `
            <div class="route-title" style="color:#d32f2f">⭐ FASTEST ROUTE (${data.shortest_route.cost} mins)</div>
            <div class="route-nodes">${data.shortest_route.path.join(' ➔ ')}</div>
        `;
        mainCard.onclick = () => activateRoute(0); 
        routeList.appendChild(mainCard);
        uiCards.push(mainCard);

        // 2. Process Alternative Routes (Index 1 to 5)
        for (let i = 0; i < data.alternatives.length; i++) {
            const route = data.alternatives[i];
            const routeIndex = i + 1; 
            const color = altColors[i % altColors.length];

            // Await the real road curve geometry for this alternative
            const altRoadCoords = await getRoadGeometry(route.coords);
            const altLine = L.polyline(altRoadCoords, { color: color, weight: 4, opacity: 0.2 }).addTo(map);
            mapLines.push(altLine);

            const altCard = document.createElement('div');
            altCard.className = 'route-card';
            altCard.style.border = `2px solid ${color}`;
            altCard.innerHTML = `
                <div class="route-title" style="color:${color}">Alternative ${routeIndex} (${route.cost} mins)</div>
                <div class="route-nodes">${route.path.join(' ➔ ')}</div>
            `;
            altCard.onclick = () => activateRoute(routeIndex);
            routeList.appendChild(altCard);
            uiCards.push(altCard);
        }

        // Automatically highlight the fastest route when it finishes loading
        activateRoute(0);

    } catch (error) {
        console.error(error);
        routeList.innerHTML = '<p style="color:red">Error connecting to Python backend.</p>';
    }
}