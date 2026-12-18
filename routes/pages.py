"""Pages endpoints."""
from main import *  # Shared application, models, and service helpers

@app.get('/favicon.ico')
def favicon():
    return '', 204

@app.get("/")
@app.get("/events")
@app.get("/events/<int:event_id>")
@app.get("/map")
@app.get("/clubs")
@app.get("/clubs/<int:club_id>")
@app.get("/flashmobs")
@app.get("/flashmobs/<int:flashmob_id>")
def index_pages(event_id=None, club_id=None, flashmob_id=None):
    return render_template("index.html")

@app.get("/admin")
def admin_page():
    return render_template("index.html")
