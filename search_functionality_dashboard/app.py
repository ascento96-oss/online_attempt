import dash
import dash_leaflet as dl
import dash_bootstrap_components as dbc
from dash import dcc, html, Input, Output, State, callback_context, no_update
import requests
import math
import uuid
import os
 
# Initialize app
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.FLATLY, dbc.icons.FONT_AWESOME])

# --- UTILITY FUNCTIONS ---
def calculate_great_circle(start_lat, start_lon, end_lat, end_lon, num_points=100):
    lat1, lon1 = math.radians(start_lat), math.radians(start_lon)
    lat2, lon2 = math.radians(end_lat), math.radians(end_lon)
    d = 2 * math.asin(math.sqrt(math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2))
    if d == 0: return [[start_lat, start_lon]]
    points = []
    for i in range(num_points + 1):
        f = i / num_points
        A = math.sin((1-f)*d) / math.sin(d)
        B = math.sin(f*d) / math.sin(d)
        x = A * math.cos(lat1) * math.cos(lon1) + B * math.cos(lat2) * math.cos(lon2)
        y = A * math.cos(lat1) * math.sin(lon1) + B * math.cos(lat2) * math.sin(lon2)
        z = A * math.sin(lat1) + B * math.sin(lat2)
        new_lat = math.atan2(z, math.sqrt(x**2 + y**2))
        new_lon = math.atan2(y, x)
        points.append([math.degrees(new_lat), math.degrees(new_lon)])
    return points

def get_driving_route(start_lat, start_lon, end_lat, end_lon):
    base_url = "http://router.project-osrm.org/route/v1/driving/"
    coordinates = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    params = {"overview": "full", "geometries": "geojson"}
    try:
        response = requests.get(base_url + coordinates, params=params)
        data = response.json()
        if data.get("code") == "Ok":
            geometry = data["routes"][0]["geometry"]["coordinates"]
            return [[coord[1], coord[0]] for coord in geometry]
    except Exception as e:
        print(f"OSRM Error: {e}")
    return []

def load_rail_data(start_lat, start_lon, end_lat, end_lon):
    return [[start_lat, start_lon], [end_lat, end_lon]]

# --- STYLING ---
SIDEBAR_STYLE = {
    "height": "100vh",
    "overflow-y": "auto",
    "border-right": "1px solid #ddd",
    "border-left": "1px solid #ddd",
    "background-color": "#f8f9fa",
    "flex-shrink": 0 
}

YEAR_BOX_STYLE = {
    "position": "absolute",
    "top": "20px",
    "left": "50%",
    "transform": "translateX(-50%)",
    "zIndex": "1000",
    "backgroundColor": "white",
    "padding": "8px 20px",
    "borderRadius": "20px", 
    "boxShadow": "0 4px 6px rgba(0,0,0,0.1)",
    "display": "flex",
    "alignItems": "center",
    "gap": "10px",
    "fontFamily": "sans-serif"
}

SEARCH_BOX_STYLE = {
    "position": "absolute",
    "top": "80px",
    "left": "50%",
    "transform": "translateX(-50%)",
    "zIndex": "1000",
    "backgroundColor": "white",
    "padding": "8px",
    "borderRadius": "10px",
    "boxShadow": "0 4px 6px rgba(0,0,0,0.1)",
    "display": "flex",
    "gap": "10px",
    "width": "400px"
}

# --- LAYOUT COMPONENTS ---

left_content = html.Div([
    html.Div([
        html.H4("A96 - Task 4", className="d-inline-block"),
        dbc.Button(html.I(className="fas fa-chevron-left"), id="btn-hide-left", color="light", size="sm", className="float-end")
    ], className="d-flex justify-content-between align-items-center mb-3"),
    html.Hr(),
    
    html.Label("Departure"),
    dbc.Button("Select Departure", id="btn-dep-mode", color="secondary", className="w-100 mb-2"),
    dbc.Row([
        dbc.Col(dbc.Input(id="dep-lat", type="number", placeholder="Lat", step="any"), width=6),
        dbc.Col(dbc.Input(id="dep-lon", type="number", placeholder="Lon", step="any"), width=6),
    ], className="mb-3"),

    html.Label("Arrival"),
    dbc.Button("Select Arrival", id="btn-arr-mode", color="secondary", className="w-100 mb-2"),
    dbc.Row([
        dbc.Col(dbc.Input(id="arr-lat", type="number", placeholder="Lat", step="any"), width=6),
        dbc.Col(dbc.Input(id="arr-lon", type="number", placeholder="Lon", step="any"), width=6),
    ], className="mb-4"),

    dbc.Button("Calculate Route", id="btn-route", color="primary", className="w-100"),
    html.Br(), html.Br(),
    dbc.Alert("Please select both points.", id="alert-msg", color="danger", is_open=False, duration=4000),
], id="left-sidebar-content", style={"padding": "20px", "width": "100%"}) 

right_content = html.Div([
    html.Div([
        html.H4("Metrics", className="d-inline-block"),
        dbc.Button(html.I(className="fas fa-chevron-right"), id="btn-hide-right", color="light", size="sm", className="float-end")
    ], className="d-flex justify-content-between align-items-center mb-3"),
    html.Hr(),
    html.H6("Cost per Block Hour ($)"),
    dbc.ListGroup([
        dbc.ListGroupItem(["Car: ", html.Span("0.0", id="cost-car", className="float-end fw-bold")]),
        dbc.ListGroupItem(["HS Rail: ", html.Span("0.0", id="cost-rail", className="float-end fw-bold")]),
        dbc.ListGroupItem(["Air: ", html.Span("0.0", id="cost-air", className="float-end fw-bold")]),
    ], flush=True, className="mb-4"),
    html.H6("Mode Choice Probability"),
    dbc.ListGroup([
        dbc.ListGroupItem(["Car: ", html.Span("0.0%", id="prob-car", className="float-end fw-bold")]),
        dbc.ListGroupItem(["High-Speed Rail: ", html.Span("0.0%", id="prob-rail", className="float-end fw-bold")]),
        dbc.ListGroupItem(["Air: ", html.Span("0.0%", id="prob-air", className="float-end fw-bold")]),
    ], flush=True),
], id="right-sidebar-content", style={"padding": "20px", "width": "100%"})

app.layout = html.Div([
    dcc.Store(id="interaction-mode", data=None),
    dcc.Store(id="waypoints", data={"dep": None, "arr": None}),
    dcc.Store(id="sidebar-states", data={"left": True, "right": True}),
    dcc.Store(id="searched-coords", data=None), # NEW: Temporarily stores search coordinates

    html.Div([
        # 1. Left Sidebar
        html.Div(id="left-sidebar", children=[left_content], style=SIDEBAR_STYLE),

        # 2. Map Container
        html.Div([
            dbc.Button(html.I(className="fas fa-bars"), id="btn-show-left", color="light", 
                       style={"position": "absolute", "top": "10px", "left": "10px", "zIndex": 1000, "display": "none"}),
            dbc.Button(html.I(className="fas fa-chart-bar"), id="btn-show-right", color="light", 
                       style={"position": "absolute", "top": "10px", "right": "10px", "zIndex": 1000, "display": "none"}),
            
            # --- YEAR SELECTION BOX ---
            html.Div([
                html.Span("Year:", className="fw-bold"),
                dbc.RadioItems(
                    id="year-selector",
                    options=[
                        {"label": "2025", "value": 2025},
                        {"label": "2050", "value": 2050},
                        {"label": "2075", "value": 2075},
                    ],
                    value=2025,
                    inline=True,
                    className="m-0"
                )
            ], style=YEAR_BOX_STYLE),

            # --- SEARCH BOX ---
            html.Div([
                dbc.Input(id="search-input", placeholder="Enter an address (e.g., 1600 Pennsylvania Ave)", style={"flex-grow": 1}),
                dbc.Button("Search", id="btn-search", color="primary")
            ], style=SEARCH_BOX_STYLE),
            
            dl.Map(center=[33.7490, -84.3880], zoom=5, children=[
                dl.TileLayer(),
                dl.LayerGroup(id="route-layers"),
                dl.LayerGroup(id="marker-layers"),
                dl.LayerGroup(id="search-marker-layer") 
            ], style={'width': '100%', 'height': '100%'}, id="map")
        ], style={"flex-grow": "1", "position": "relative", "height": "100vh", "min-width": "0"}),

        # 3. Right Sidebar
        html.Div(id="right-sidebar", children=[right_content], style=SIDEBAR_STYLE),
    ], style={"display": "flex", "width": "100%", "height": "100vh", "overflow": "hidden"})
])

# --- CALLBACKS ---

# 1. Sidebar Toggle
@app.callback(
    [Output("left-sidebar", "style"), Output("right-sidebar", "style"),
     Output("btn-show-left", "style"), Output("btn-show-right", "style"),
     Output("sidebar-states", "data"), Output("map", "invalidateSize")],
    [Input("btn-hide-left", "n_clicks"), Input("btn-show-left", "n_clicks"),
     Input("btn-hide-right", "n_clicks"), Input("btn-show-right", "n_clicks")],
    [State("sidebar-states", "data")]
)
def toggle_sidebars(hl, sl, hr, sr, states):
    trigger = callback_context.triggered_id
    if trigger == "btn-hide-left": states["left"] = False
    elif trigger == "btn-show-left": states["left"] = True
    elif trigger == "btn-hide-right": states["right"] = False
    elif trigger == "btn-show-right": states["right"] = True

    left_style = SIDEBAR_STYLE.copy()
    left_style["width"] = "25%" if states["left"] else "0px"
    left_style["display"] = "block" if states["left"] else "none"

    right_style = SIDEBAR_STYLE.copy()
    right_style["width"] = "25%" if states["right"] else "0px"
    right_style["display"] = "block" if states["right"] else "none"

    show_left_btn = {"position": "absolute", "top": "10px", "left": "10px", "zIndex": 1000, "display": "block" if not states["left"] else "none"}
    show_right_btn = {"position": "absolute", "top": "10px", "right": "10px", "zIndex": 1000, "display": "block" if not states["right"] else "none"}

    return left_style, right_style, show_left_btn, show_right_btn, states, str(uuid.uuid4())

# 2. COMBINED Mode Selection & Map Clicks
@app.callback(
    [Output("interaction-mode", "data"), Output("btn-dep-mode", "active"), Output("btn-arr-mode", "active"),
     Output("dep-lat", "value"), Output("dep-lon", "value"),
     Output("arr-lat", "value"), Output("arr-lon", "value"),
     Output("searched-coords", "data", allow_duplicate=True)], # Allow updating this to clear consumed coordinates
    [Input("btn-dep-mode", "n_clicks"), Input("btn-arr-mode", "n_clicks"), Input("map", "click_lat_lng")],
    [State("interaction-mode", "data"), State("searched-coords", "data")],
    prevent_initial_call=True
)
def handle_location_inputs(n_dep, n_arr, click_lat_lng, mode, searched_coords):
    trigger = callback_context.triggered_id
    
    new_mode = mode if mode else no_update
    dep_active = True if mode == "dep" else False
    arr_active = True if mode == "arr" else False
    
    d_lat, d_lon, a_lat, a_lon = no_update, no_update, no_update, no_update
    new_searched_coords = no_update

    # If clicked "Select Departure"
    if trigger == "btn-dep-mode":
        new_mode = "dep"
        dep_active = True
        arr_active = False
        if searched_coords: # Inherit coordinates from the last search
            d_lat, d_lon = searched_coords
            new_searched_coords = None # Consume it so it's not reused accidentally
            
    # If clicked "Select Arrival"
    elif trigger == "btn-arr-mode":
        new_mode = "arr"
        dep_active = False
        arr_active = True
        if searched_coords: # Inherit coordinates from the last search
            a_lat, a_lon = searched_coords
            new_searched_coords = None # Consume it so it's not reused accidentally

    # If clicked the map itself
    elif trigger == "map":
        if click_lat_lng and mode:
            lat, lon = click_lat_lng
            lat, lon = round(lat, 4), round(lon, 4)
            if mode == "dep":
                d_lat, d_lon = lat, lon
            elif mode == "arr":
                a_lat, a_lon = lat, lon

    return new_mode, dep_active, arr_active, d_lat, d_lon, a_lat, a_lon, new_searched_coords

# 3. Inputs -> Markers
@app.callback(
    [Output("marker-layers", "children"), Output("waypoints", "data")],
    [Input("dep-lat", "value"), Input("dep-lon", "value"), Input("arr-lat", "value"), Input("arr-lon", "value")]
)
def update_map_markers(d_lat, d_lon, a_lat, a_lon):
    markers = []
    waypoints = {"dep": None, "arr": None}
    if d_lat is not None and d_lon is not None:
        markers.append(dl.Marker(position=[d_lat, d_lon], title="Departure", children=[dl.Tooltip("Departure")]))
        waypoints["dep"] = [d_lat, d_lon]
    if a_lat is not None and a_lon is not None:
        markers.append(dl.Marker(position=[a_lat, a_lon], title="Arrival", children=[dl.Tooltip("Arrival")]))
        waypoints["arr"] = [a_lat, a_lon]
    return markers, waypoints

# 4. Route Calc 
@app.callback(
    [Output("route-layers", "children"), Output("alert-msg", "is_open"),
     Output("cost-car", "children"), Output("cost-rail", "children"), Output("cost-air", "children"),
     Output("prob-car", "children"), Output("prob-rail", "children"), Output("prob-air", "children")],
    [Input("btn-route", "n_clicks")],
    [State("waypoints", "data"), State("year-selector", "value")]
)
def calculate_route(n_clicks, waypoints, year):
    if not n_clicks: return no_update
    dep = waypoints.get("dep")
    arr = waypoints.get("arr")
    if not dep or not arr: return [], True, no_update, no_update, no_update, no_update, no_update, no_update

    car_path = get_driving_route(dep[0], dep[1], arr[0], arr[1])
    car_layer = dl.Polyline(positions=car_path, color="blue", weight=5, children=[dl.Tooltip("Car Route")])
    air_path = calculate_great_circle(dep[0], dep[1], arr[0], arr[1])
    air_layer = dl.Polyline(positions=air_path, color="red", weight=3, dashArray="10, 10", children=[dl.Tooltip("Air")])
    rail_path = load_rail_data(dep[0], dep[1], arr[0], arr[1])
    rail_layer = dl.Polyline(positions=rail_path, color="green", weight=4, children=[dl.Tooltip("Rail")])

    dist = abs(dep[0]-arr[0]) + abs(dep[1]-arr[1])
    mult = 1.0 if year == 2025 else (1.2 if year == 2050 else 1.5)
    
    return [car_layer, rail_layer, air_layer], False, \
           f"${(dist*10*mult):.2f}", f"${(dist*15*mult):.2f}", f"${(dist*40*mult):.2f}", "50%", "15%", "35%"

# 5. Address Search
@app.callback(
    [Output("map", "center"), Output("map", "zoom"), Output("search-marker-layer", "children"), 
     Output("searched-coords", "data")], # Save to store
    [Input("btn-search", "n_clicks"), Input("search-input", "n_submit")],
    [State("search-input", "value")],
    prevent_initial_call=True
)
def search_address(n_clicks, n_submit, address):
    if not address:
        return no_update, no_update, no_update, no_update

    url = "https://nominatim.openstreetmap.org/search"
    params = {"format": "json", "q": address}
    headers = {"User-Agent": "DashMapApp/1.0"}
    
    try:
        response = requests.get(url, params=params, headers=headers)
        data = response.json()
        
        if data:
            lat = float(data[0]["lat"])
            lon = float(data[0]["lon"])
            display_name = data[0]["display_name"]
            
            center = [round(lat, 4), round(lon, 4)]
            marker = [dl.Marker(position=center, children=[dl.Popup(display_name)])]
            
            # Send the center to `searched-coords` 
            return center, 16, marker, center
            
    except Exception as e:
        print(f"Geocoding Error: {e}")
        
    return no_update, no_update, no_update, no_update

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)