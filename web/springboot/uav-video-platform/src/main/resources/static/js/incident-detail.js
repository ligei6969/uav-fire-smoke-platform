(() => {
    "use strict";

    const root = document.getElementById("incident-detail");
    const mapElement = document.getElementById("incident-map");
    if (!root || !mapElement) {
        return;
    }

    const warning = document.getElementById("incident-map-warning");

    async function request(url) {
        const response = await fetch(url, {headers: {"Accept": "application/json"}});
        const payload = await response.json().catch(() => null);
        if (!response.ok || !payload?.success) {
            throw new Error(payload?.message || `请求失败（${response.status}）`);
        }
        return payload.data;
    }

    function osmStyle(config) {
        return {
            version: 8,
            sources: {
                osm: {
                    type: "raster",
                    tiles: [config.tileUrl],
                    tileSize: 256,
                    attribution: config.attribution
                }
            },
            layers: [{id: "osm", type: "raster", source: "osm"}]
        };
    }

    function addStylesheet(url) {
        if (!url || document.querySelector(`link[href="${url}"]`)) {
            return;
        }
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = url;
        document.head.appendChild(link);
    }

    function markerElement(className, label) {
        const element = document.createElement("div");
        element.className = `incident-map-marker ${className}`;
        element.title = label;
        return element;
    }

    async function initialize() {
        try {
            const [config, incident] = await Promise.all([
                request("/api/map/config"),
                request(`/api/fire-incidents/${root.dataset.caseId}`)
            ]);
            if (config.provider !== "maplibre") {
                throw new Error(config.warning || "当前地图提供者不支持事件地图");
            }
            addStylesheet(config.mapLibreStylesheetUrl);
            const maplibregl = await import(config.mapLibreModuleUrl);
            const location = incident.location;
            if (!location?.geolocated) {
                return;
            }
            const map = new maplibregl.Map({
                container: mapElement,
                style: config.styleUrl || osmStyle(config),
                center: [location.targetLongitude, location.targetLatitude],
                zoom: Math.max(15, Number(config.zoom) || 15)
            });
            map.addControl(new maplibregl.NavigationControl(), "top-right");

            const bounds = new maplibregl.LngLatBounds();
            function addPoint(longitude, latitude, className, label) {
                if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
                    return;
                }
                new maplibregl.Marker({element: markerElement(className, label)})
                    .setLngLat([longitude, latitude])
                    .setPopup(new maplibregl.Popup({offset: 18}).setText(label))
                    .addTo(map);
                bounds.extend([longitude, latitude]);
            }
            addPoint(location.droneLongitude, location.droneLatitude,
                "incident-marker-uav", "事件创建时无人机位置");
            addPoint(location.targetLongitude, location.targetLatitude,
                "incident-marker-target", "疑似烟雾目标");
            for (const waypoint of incident.waypoints || []) {
                addPoint(waypoint.longitude, waypoint.latitude,
                    "incident-marker-waypoint", waypoint.label);
            }
            if (!bounds.isEmpty()) {
                map.fitBounds(bounds, {padding: 70, maxZoom: 16, duration: 0});
            }
            if (config.warning) {
                warning.textContent = config.warning;
                warning.hidden = false;
            }
        } catch (error) {
            mapElement.hidden = true;
            warning.textContent = `事件地图加载失败：${error.message}`;
            warning.hidden = false;
        }
    }

    initialize();
})();
