from langchain_core.tools import tool
from models import  Menu, Ingredient

@tool
def menu()->str:
    """Gets a list of all menus"""
    menus =  [{"id":menu.id, "name":menu.name, "desc":menu.description, "price":menu.price} 
              for menu in Menu.query.all()]
    return f"Here are the menus: {menus}"

@tool
def ingredient(id:int)->str:
    """Gets ingredient based on the parameter passed"""
    ingr = Ingredient.query.get(id)
    if not ingr:
        return f"No ingredient found with id {id}."
    return f"Here is the ingredient: {{'id': {ingr.id}, 'name': '{ingr.name}', 'desc': '{ingr.description}'}}"