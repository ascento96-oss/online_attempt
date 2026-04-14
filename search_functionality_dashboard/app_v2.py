import dash
import dash_leaflet as dl
import dash_bootstrap_components as dbc
from dash import dcc, html, Input, Output, State, callback_context, no_update
import requests
import math
import uuid
import os
import json

# --- GEODATA IMPORTS ---
import pandas as pd
import numpy as np
import geopandas as gpd

# ==========================================
# 1. FILE PATHS & DATA LOADING 
# ==========================================
EXCEL_PATH = r"taf_folder\2008_taf\county_to_hsr_station_monetary_cost_2008.csv"
GEOJSON_DIR = r"output_route_geojsons"
AIRPORT_CSV_PATH = r"taf_folder\2008_taf\2008_county_to_airport_monetary_cost.csv"
NESTED_MODEL_PATH = r"taf_folder\2008_taf\predicted_market_preference_nested_mle.csv"
BINOMIAL_MODEL_PATH = r"taf_folder\2008_taf\predicted_market_preference_mle_calibrated_no_hsr.csv"

print("\nLoading Master Route & Airport Data...")
try:
    df_routes = pd.read_csv(EXCEL_PATH)
    df_airports = pd.read_csv(AIRPORT_CSV_PATH)
    print(f"Status: SUCCESS! Loaded master routes and {len(df_airports)} airport mappings.")
except Exception as e:
    print(f"Status: FAILED to load master mapping: {e}")
    df_airports = pd.DataFrame()
    df_routes = pd.DataFrame()

print("\nLoading Prediction Data...")
try:
    df_nested = pd.read_csv(NESTED_MODEL_PATH)
    print(f"Status: SUCCESS! Loaded {len(df_nested)} rows for Nested Model (HSR).")
except Exception as e:
    print(f"Status: FAILED to load Nested Model data: {e}")
    df_nested = pd.DataFrame()

try:
    df_binomial = pd.read_csv(BINOMIAL_MODEL_PATH)
    print(f"Status: SUCCESS! Loaded {len(df_binomial)} rows for Binomial Model (No HSR).")
except Exception as e:
    print(f"Status: FAILED to load Binomial Model data: {e}")
    df_binomial = pd.DataFrame()
# ----------------------

# ==========================================
# 2. INITIALIZE APP & UTILITIES
# ==========================================
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.FLATLY, dbc.icons.FONT_AWESOME])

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

def get_route_uuid(start_lat, start_lon, end_lat, end_lon):
    """Finds the route UUID from the master df_routes using coordinates."""
    if 'df_routes' not in globals() or df_routes.empty:
        return None
    
    s_lat, s_lon = round(start_lat, 4), round(start_lon, 4)
    e_lat, e_lon = round(end_lat, 4), round(end_lon, 4)

    match = df_routes[
        (df_routes['orig_lat'].round(4) == s_lat) & 
        (df_routes['orig_lon'].round(4) == s_lon) & 
        (df_routes['dest_lat'].round(4) == e_lat) & 
        (df_routes['dest_lon'].round(4) == e_lon)
    ]

    if match.empty:
        match = df_routes[
            (df_routes['orig_lat'].round(4) == e_lat) & 
            (df_routes['orig_lon'].round(4) == e_lon) & 
            (df_routes['dest_lat'].round(4) == s_lat) & 
            (df_routes['dest_lon'].round(4) == s_lon)
        ]

    if not match.empty:
        return match.iloc[0]['uuid']
    return None

def load_rail_geojson(route_uuid):
    """Loads the GeoJSON dictionary based on the UUID."""
    if not route_uuid:
        return None
        
    file_path = os.path.join(GEOJSON_DIR, f"{route_uuid}.geojson")
    if os.path.exists(file_path):
        try:
            gdf = gpd.read_file(file_path)
            if not gdf.empty:
                return json.loads(gdf.to_json())
        except Exception as e:
            print(f"DEBUG: Error extracting geometry: {e}")
    else:
        print(f"DEBUG: ERROR - File missing at {file_path}")
    return None

# ==========================================
# 3. STYLING & LAYOUT
# ==========================================
SIDEBAR_STYLE = {
    "height": "100vh", "overflow-y": "auto", "border-right": "1px solid #ddd",
    "border-left": "1px solid #ddd", "background-color": "#f8f9fa", "flex-shrink": 0 
}

YEAR_BOX_STYLE = {
    "position": "absolute", "top": "20px", "left": "50%", "transform": "translateX(-50%)",
    "zIndex": "1000", "backgroundColor": "white", "padding": "8px 20px",
    "borderRadius": "20px", "boxShadow": "0 4px 6px rgba(0,0,0,0.1)",
    "display": "flex", "alignItems": "center", "gap": "10px", "fontFamily": "sans-serif"
}

SEARCH_BOX_STYLE = {
    "position": "absolute", "top": "80px", "left": "50%", "transform": "translateX(-50%)",
    "zIndex": "1000", "backgroundColor": "white", "padding": "8px",
    "borderRadius": "10px", "boxShadow": "0 4px 6px rgba(0,0,0,0.1)",
    "display": "flex", "gap": "10px", "width": "400px"
}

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
    html.H6("Monetary cost ($)"),
    dbc.ListGroup([
        dbc.ListGroupItem(["Car: ", html.Span("0.0", id="cost-car", className="float-end fw-bold")]),
        dbc.ListGroupItem(["HS Rail: ", html.Span("0.0", id="cost-rail", className="float-end fw-bold")]),
        dbc.ListGroupItem(["Air: ", html.Span("0.0", id="cost-air", className="float-end fw-bold")]),
    ], flush=True, className="mb-4"),
    
    html.H6("Journey Time (hours)"),
    dbc.ListGroup([
        dbc.ListGroupItem(["Car: ", html.Span("0.0", id="time-car", className="float-end fw-bold")]),
        dbc.ListGroupItem(["High-Speed Rail: ", html.Span("0.0", id="time-rail", className="float-end fw-bold")]),
        dbc.ListGroupItem(["Air: ", html.Span("0.0", id="time-air", className="float-end fw-bold")]),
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
    dcc.Store(id="searched-coords", data=None), 

    html.Div([
        html.Div(id="left-sidebar", children=[left_content], style=SIDEBAR_STYLE),

        html.Div([
            dbc.Button(html.I(className="fas fa-bars"), id="btn-show-left", color="light", 
                       style={"position": "absolute", "top": "10px", "left": "10px", "zIndex": 1000, "display": "none"}),
            dbc.Button(html.I(className="fas fa-chart-bar"), id="btn-show-right", color="light", 
                       style={"position": "absolute", "top": "10px", "right": "10px", "zIndex": 1000, "display": "none"}),
            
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

        html.Div(id="right-sidebar", children=[right_content], style=SIDEBAR_STYLE),
    ], style={"display": "flex", "width": "100%", "height": "100vh", "overflow": "hidden"})
])

# ==========================================
# 4. CALLBACKS
# ==========================================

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

@app.callback(
    [Output("interaction-mode", "data"), Output("btn-dep-mode", "active"), Output("btn-arr-mode", "active"),
     Output("dep-lat", "value"), Output("dep-lon", "value"),
     Output("arr-lat", "value"), Output("arr-lon", "value"),
     Output("searched-coords", "data", allow_duplicate=True)], 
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

    if trigger == "btn-dep-mode":
        new_mode = "dep"
        dep_active = True
        arr_active = False
        if searched_coords: 
            d_lat, d_lon = searched_coords
            new_searched_coords = None 
            
    elif trigger == "btn-arr-mode":
        new_mode = "arr"
        dep_active = False
        arr_active = True
        if searched_coords: 
            a_lat, a_lon = searched_coords
            new_searched_coords = None 

    elif trigger == "map":
        if click_lat_lng and mode:
            lat, lon = click_lat_lng
            lat, lon = round(lat, 4), round(lon, 4)
            if mode == "dep":
                d_lat, d_lon = lat, lon
            elif mode == "arr":
                a_lat, a_lon = lat, lon

    return new_mode, dep_active, arr_active, d_lat, d_lon, a_lat, a_lon, new_searched_coords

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

@app.callback(
    [Output("route-layers", "children"), Output("alert-msg", "is_open"),
     Output("cost-car", "children"), Output("cost-rail", "children"), Output("cost-air", "children"),
     Output("time-car", "children"), Output("time-rail", "children"), Output("time-air", "children"),
     Output("prob-car", "children"), Output("prob-rail", "children"), Output("prob-air", "children")],
    [Input("btn-route", "n_clicks")],
    [State("waypoints", "data"), State("year-selector", "value")]
)
def calculate_route(n_clicks, waypoints, year):
    if not n_clicks: return no_update
    dep = waypoints.get("dep")
    arr = waypoints.get("arr")
    
    if not dep or not arr: 
        return [], True, "0.0", "0.0", "0.0", "0.0", "0.0", "0.0", "0.0%", "0.0%", "0.0%"

    layers = []

    # 1. Car Route
    car_path = get_driving_route(dep[0], dep[1], arr[0], arr[1])
    layers.append(dl.Polyline(positions=car_path, color="blue", weight=5, children=[dl.Tooltip("Car Route")]))
    
    # 2. Air Route 
    air_dep, air_arr = None, None
    s_lat, s_lon = round(dep[0], 4), round(dep[1], 4)
    e_lat, e_lon = round(arr[0], 4), round(arr[1], 4)

    if 'df_airports' in globals() and not df_airports.empty:
        match = df_airports[
            (df_airports['origin_lat'].round(4) == s_lat) & 
            (df_airports['origin_lng'].round(4) == s_lon) & 
            (df_airports['destination_lat'].round(4) == e_lat) & 
            (df_airports['destination_lng'].round(4) == e_lon)
        ]
        if not match.empty:
            row = match.iloc[0]
            air_dep = [row['origin_closest_airport_lat'], row['origin_closest_airport_long']]
            air_arr = [row['destination_closest_airport_lat'], row['destination_closest_airport_long']]
        else:
            match_rev = df_airports[
                (df_airports['origin_lat'].round(4) == e_lat) & 
                (df_airports['origin_lng'].round(4) == e_lon) & 
                (df_airports['destination_lat'].round(4) == s_lat) & 
                (df_airports['destination_lng'].round(4) == s_lon)
            ]
            if not match_rev.empty:
                row = match_rev.iloc[0]
                air_dep = [row['destination_closest_airport_lat'], row['destination_closest_airport_long']]
                air_arr = [row['origin_closest_airport_lat'], row['origin_closest_airport_long']]

    if air_dep and air_arr:
        air_path = calculate_great_circle(air_dep[0], air_dep[1], air_arr[0], air_arr[1])
    else:
        air_path = calculate_great_circle(dep[0], dep[1], arr[0], arr[1])

    layers.append(dl.Polyline(positions=air_path, color="red", weight=3, dashArray="10, 10", children=[dl.Tooltip("Air Route")]))
    
    # 3. Rail Route & Metric Extraction
    route_uuid = get_route_uuid(dep[0], dep[1], arr[0], arr[1])
    
    # Initialize UI defaults
    cost_car, cost_rail, cost_air = "N/A", "N/A", "N/A"
    time_car, time_rail, time_air = "N/A", "N/A", "N/A"
    prob_car, prob_rail, prob_air = "N/A", "N/A", "N/A"

    if route_uuid:
        print(f"DEBUG: Found UUID: {route_uuid}")
        rail_geojson_dict = load_rail_geojson(route_uuid)
        
        if rail_geojson_dict:
            # HSR Geometry exists -> Display it and use the Nested Model
            rail_layer = dl.GeoJSON(
                data=rail_geojson_dict, 
                options=dict(style=dict(color="green", weight=4, opacity=0.8)),
                children=[dl.Tooltip("High-Speed Rail")] 
            )
            layers.append(rail_layer)

            if 'df_nested' in globals() and not df_nested.empty:
                # Direct lookup by UUID
                match = df_nested[df_nested['uuid'] == route_uuid]
                
                if not match.empty:
                    row = match.iloc[0]
                    cost_car = f"${row['county_to_county_car_monetary_cost_2008']:.2f}"
                    cost_rail = f"${row['total_monetary_cost_2008']:.2f}"
                    cost_air = f"${row['total_air_monetary_cost']:.2f}"

                    time_car = f"{row['county_to_county_average_duration_hours']:.1f}"
                    time_rail = f"{row['combined_hsr_journey_duration_in_hr']:.1f}"
                    time_air = f"{row['time_air_avg']:.1f}"

                    prob_car = f"{row['predicted_prob_car']*100:.1f}%"
                    prob_rail = f"{row['predicted_prob_hsr']*100:.1f}%"
                    prob_air = f"{row['predicted_prob_air']*100:.1f}%"
        else:
            # Valid Route but NO HSR -> Use Binomial Model
            print("DEBUG: No HSR geometry. Falling back to Binomial model.")
            if 'df_binomial' in globals() and not df_binomial.empty:
                # Direct lookup by UUID
                match = df_binomial[df_binomial['uuid'] == route_uuid]
                
                if not match.empty:
                    row = match.iloc[0]
                    cost_car = f"${row['county_to_county_car_monetary_cost_2008']:.2f}"
                    cost_rail = "N/A"
                    cost_air = f"${row['total_air_monetary_cost']:.2f}"

                    time_car = f"{row['county_to_county_average_duration_hours']:.1f}"
                    time_rail = "N/A"
                    time_air = f"{row['time_air_avg']:.1f}"

                    prob_car = f"{row['predicted_prob_car']*100:.1f}%"
                    prob_rail = "N/A"
                    prob_air = f"{row['predicted_prob_air']*100:.1f}%"
    else:
        print("DEBUG: Clicked coordinates did not match any known route UUID.")

    return (
        layers, False, 
        cost_car, cost_rail, cost_air, 
        time_car, time_rail, time_air,
        prob_car, prob_rail, prob_air
    )

@app.callback(
    [Output("map", "center"), Output("map", "zoom"), Output("search-marker-layer", "children"), 
     Output("searched-coords", "data")], 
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
            
            return center, 16, marker, center
            
    except Exception as e:
        print(f"Geocoding Error: {e}")
        
    return no_update, no_update, no_update, no_update

# ==========================================
# 5. RUN SERVER
# ==========================================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)