import logging
import random
import asyncio
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Response
from httpx import AsyncClient, Timeout, ConnectTimeout, RequestError
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc
from database import SessionLocal, engine, get_db
from models import Country, Base
from PIL import Image, ImageDraw, ImageFont
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

Base.metadata.create_all(bind=engine)

async def get_country_data():
    try:
        async with AsyncClient() as client:
            r = await client.get('https://restcountries.com/v2/all?fields=name,capital,region,population,flag,currencies')
            r.raise_for_status()
            return r.json()
    except RequestError as e:
        logger.error(f"Could not fetch data from restcountries: {e}")
        raise HTTPException(status_code=503, detail={"error": "External data source unavailable", "details": "Could not fetch data from restcountries"})


async def get_exchange_rate(max_retries: int = 3, delay: float = 2.0):
    timeout = Timeout(15.0)
    for attempt in range(1, max_retries +1):
        try:
            async with AsyncClient(timeout=timeout) as client:
                r = await client.get('https://open.er-api.com/v6/latest/USD')
                r.raise_for_status()
                return r.json()
        except (ConnectTimeout, RequestError) as e:
            logger.error(f"Attempt {attempt} failed: {type(e).__name__} - {e}")
            if attempt < max_retries:
                logger.info(f"Retrying in {delay} seconds...")
                await asyncio.sleep(delay)
            else:
                logger.error("Could not fetch data from open.er-api")
                return {"rates": {}}

def generate_summary_image(db: Session):
    if not os.path.exists("cache"):
        os.makedirs("cache")

    total_countries = db.query(Country).count()
    top_5_gdp = db.query(Country).order_by(desc(Country.estimated_gdp)).limit(5).all()
    last_refreshed = db.query(Country).order_by(desc(Country.last_refreshed_at)).first()
    
    img = Image.new('RGB', (800, 600), color = (73, 109, 137))
    d = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arial.ttf", 20)
        title_font = ImageFont.truetype("arial.ttf", 30)
    except Exception as e:
        logger.warning(f"Could not load font: {e}. Using default font.")
        font = ImageFont.load_default()
        title_font = ImageFont.load_default()

    d.text((10,10), "Country Data Summary", font=title_font, fill=(255,255,255))
    d.text((10, 50), f"Total Countries: {total_countries}", font=font, fill=(255,255,255))
    if last_refreshed:
        d.text((10, 80), f"Last Refresh: {last_refreshed.last_refreshed_at.strftime('%Y-%m-%d %H:%M:%S')}", font=font, fill=(255,255,255))

    d.text((10, 120), "Top 5 Countries by Estimated GDP:", font=font, fill=(255,255,255))
    y_pos = 150
    for country in top_5_gdp:
        gdp_in_billions = country.estimated_gdp / 1_000_000_000
        d.text((10, y_pos), f"- {country.name}: ${gdp_in_billions:.2f}B", font=font, fill=(255,255,255))
        y_pos += 30

    img.save("cache/summary.png")

@app.post("/countries/refresh")
async def refresh_data(db: Session = Depends(get_db)):
    country_data, exchange_data = await asyncio.gather(
        get_country_data(),
        get_exchange_rate()
    )
    exchange_rates = exchange_data.get("rates", {})

    for country_info in country_data:
        name = country_info.get("name")
        population = country_info.get("population")
        currencies = country_info.get("currencies")

        if not name or not population or not currencies:
            continue

        currency_code = currencies[0].get("code") if currencies else None
        exchange_rate = exchange_rates.get(currency_code) if currency_code else None
        
        estimated_gdp = 0
        if population and exchange_rate:
            random_multiplier = random.uniform(1000, 2000)
            estimated_gdp = population * random_multiplier / exchange_rate

        country = db.query(Country).filter(Country.name == name).first()
        if country:
            country.capital = country_info.get("capital")
            country.region = country_info.get("region")
            country.population = population
            country.currency_code = currency_code
            country.exchange_rate = exchange_rate
            country.estimated_gdp = estimated_gdp
            country.flag_url = country_info.get("flag")
            country.last_refreshed_at = datetime.now(timezone.utc)
        else:
            country = Country(
                name=name,
                capital=country_info.get("capital"),
                region=country_info.get("region"),
                population=population,
                currency_code=currency_code,
                exchange_rate=exchange_rate,
                estimated_gdp=estimated_gdp,
                flag_url=country_info.get("flag"),
                last_refreshed_at=datetime.now(timezone.utc)
            )
            db.add(country)
    
    db.commit()
    generate_summary_image(db)
    return {"message": "Data refreshed successfully."}

@app.get("/countries")
def get_countries(region: str = None, currency: str = None, sort: str = None, db: Session = Depends(get_db)):
    query = db.query(Country)
    if region:
        query = query.filter(Country.region == region)
    if currency:
        query = query.filter(Country.currency_code == currency)
    if sort:
        if sort == "gdp_desc":
            query = query.order_by(desc(Country.estimated_gdp))
        elif sort == "gdp_asc":
            query = query.order_by(asc(Country.estimated_gdp))
    return query.all()

@app.get("/countries/image")
def get_summary_image():
    try:
        with open("cache/summary.png", "rb") as f:
            return Response(content=f.read(), media_type="image/png")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail={"error": "Summary image not found"})

@app.get("/countries/{name}")
def get_country(name: str, db: Session = Depends(get_db)):
    country = db.query(Country).filter(Country.name == name).first()
    if not country:
        raise HTTPException(status_code=404, detail={"error": "Country not found"})
    return country

@app.delete("/countries/{name}")
def delete_country(name: str, db: Session = Depends(get_db)):
    country = db.query(Country).filter(Country.name == name).first()
    if not country:
        raise HTTPException(status_code=404, detail={"error": "Country not found"})
    db.delete(country)
    db.commit()
    return {"message": f"Country {name} deleted successfully."}

@app.get("/status")
def get_status(db: Session = Depends(get_db)):
    total_countries = db.query(Country).count()
    last_refreshed = db.query(Country).order_by(desc(Country.last_refreshed_at)).first()
    return {
        "total_countries": total_countries,
        "last_refreshed_at": last_refreshed.last_refreshed_at.isoformat() if last_refreshed else None
    }