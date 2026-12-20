import os
import json
import requests
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "foodai-local-dev-key")

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")


def ask_ollama(ingredients):
    prompt = f"""
Jesteś FoodAI, pomocnym asystentem kulinarnym. Odpowiadaj po polsku.
Na podstawie składników użytkownika zaproponuj dokładnie 4 różne, realistyczne przepisy.
Składniki użytkownika: {", ".join(ingredients)}

Zwróć WYŁĄCZNIE poprawny JSON w formacie:
{{
  "recipes": [
    {{
      "name": "Nazwa dania",
      "ingredients": ["składnik 1", "składnik 2"],
      "optional": ["opcjonalny składnik"],
      "time": "25 minut",
      "instructions": ["Krok 1", "Krok 2", "Krok 3"]
    }}
  ]
}}
Wykorzystuj przede wszystkim podane składniki. Nie zakładaj, że użytkownik ma dużo dodatkowych produktów.
Jeśli potrzebny jest dodstawowy produkt, którego nie ma na liście, oznacz go jako opcjonalny.
Nie podawaj porad medycznych ani nie wymyślaj dokładnych wartości odżywczych.
"""
    response = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": "Jesteś dokładnym asystentem kulinarnym. Zwracaj wyłącznie wymagany JSON."},
                {"role": "user", "content": prompt}
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.7}
        },
        timeout=180
    )
    response.raise_for_status()
    content = response.json()["message"]["content"]
    data = json.loads(content)
    recipes = data.get("recipes", [])
    if not isinstance(recipes, list):
        raise ValueError("AI zwróciło nieprawidłowy format przepisów.")
    return recipes[:4]


@app.route("/", methods=["GET", "POST"])
def index():
    ingredients = session.get("ingredients", [])
    recipes = session.get("recipes", [])
    saved = session.get("saved", [])

    if request.method == "POST":
        action = request.form.get("action")

        if action == "add":
            item = request.form.get("ingredient", "").strip()
            if item and item.lower() not in [x.lower() for x in ingredients]:
                ingredients.append(item)
                session["ingredients"] = ingredients
            return redirect(url_for("index"))

        if action == "remove":
            item = request.form.get("ingredient", "")
            ingredients = [x for x in ingredients if x != item]
            session["ingredients"] = ingredients
            return redirect(url_for("index"))

        if action == "clear":
            session["ingredients"] = []
            session["recipes"] = []
            return redirect(url_for("index"))

        if action == "generate":
            if not ingredients:
                flash("Najpierw dodaj przynajmniej jeden składnik.")
                return redirect(url_for("index"))
            try:
                session["recipes"] = ask_ollama(ingredients)
                if not session["recipes"]:
                    flash("AI nie zwróciło przepisów. Spróbuj ponownie.")
            except requests.exceptions.ConnectionError:
                flash("Nie mogę połączyć się z Ollamą. Upewnij się, że Ollama jest uruchomiona.")
            except requests.exceptions.Timeout:
                flash("Generowanie trwało zbyt długo. Spróbuj ponownie.")
            except requests.exceptions.HTTPError as e:
                flash(f"Ollama zwróciła błąd: {e}. Sprawdź, czy pobrany jest model {MODEL}.")
            except Exception as e:
                flash(f"Wystąpił problem podczas generowania: {e}")
            return redirect(url_for("index"))

        if action == "save":
            recipe = {
                "name": request.form.get("name", "Przepis"),
                "ingredients": request.form.get("ingredients", "").split("|||"),
                "optional": request.form.get("optional", "").split("|||"),
                "time": request.form.get("time", ""),
                "instructions": request.form.get("instructions", "").split("|||")
            }
            if recipe not in saved:
                saved.append(recipe)
                session["saved"] = saved
                flash("Przepis zapisano w ulubionych.")
            return redirect(url_for("index"))

        if action == "unsave":
            name = request.form.get("name")
            saved = [r for r in saved if r.get("name") != name]
            session["saved"] = saved
            return redirect(url_for("index"))

    return render_template("index.html", ingredients=ingredients, recipes=recipes, saved=saved, model=MODEL)


if __name__ == "__main__":
    app.run(debug=True)
