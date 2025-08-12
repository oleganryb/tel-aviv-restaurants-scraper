# Restaurants in Tel Aviv-Yafo — Overpass API Scraper

**Project Description:**  
This scraper collects restaurant data from OpenStreetMap via the Overpass API, using either a bounding box or a city name.  
It retrieves: name, cuisine, address, phone, website, opening hours, coordinates, OSM object type, and OSM ID.

**Key Features:**
- API-based scraping (JSON parsing, no HTML, no captchas)
- Geospatial data (lat/lon)
- Easily adaptable to any city and object type
- CSV export (UTF-8 BOM for Excel compatibility)

---

## 📊 Example Output
![CSV output](screenshot_csv.png)

---

## 🛠 Code Snippet — Building the Overpass Query
```python
def build_query_bbox(south: float, west: float, north: float, east: float) -> str:
    """Build Overpass QL query by bounding box (south,west,north,east)."""
    return f"""
    [out:json][timeout:180];
    (
      node["amenity"="restaurant"]({south},{west},{north},{east});
      way["amenity"="restaurant"]({south},{west},{north},{east});
      relation["amenity"="restaurant"]({south},{west},{north},{east});
    );
    out tags center;
    """
```
![build_query_bbox](screenshot_query.png)

---

## ⚙ Code Snippet — Executing the Query and Saving CSV
![main logic](screenshot_main.png)

---

## 🚀 How to Run
```bash
python restaurant_scraper.py --bbox "32.03,34.73,32.15,34.87" --out data/restaurants.csv
```

---
