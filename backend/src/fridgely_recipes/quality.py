"""Small, explicit checks for defects observed in real generated recipes.

This is not a general food-safety or semantic certification engine.
Thermometer endpoints: https://www.fda.gov/food/buy-store-serve-safe-food/safe-food-handling
"""
import re
import math


class RecipeQualityError(ValueError):
    """A fixed, nonprivate reason for withholding an unusable content candidate."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


HERBS = {'herb', 'herbs', 'parsley', 'basil', 'oregano', 'cilantro', 'coriander',
         'dill', 'rosemary', 'thyme', 'mint', 'chives'}
CHECKED_EXTRAS = {
    'salt': {'salt'}, 'pepper': {'pepper'},
    'oil': {'oil'}, 'bread': {'bread', 'toast'}, 'lemon': {'lemon', 'lemons'},
    'lemons': {'lemon', 'lemons'}, 'herb': HERBS, 'herbs': HERBS,
    **{name: {name} for name in HERBS - {'herb', 'herbs'}},
}


def optional_side(words):
    if words[:1] == ['garnish'] or words[:2] == ['serve', 'with']:
        return True
    return (len(words) >= 3 and words[0] == 'serve' and
            words[1] in {'hot', 'warm', 'cold', 'chilled'} and words[2] == 'with')


def review_unlisted_extras(recipe, names):
    """Check the observed English extras; this is not arbitrary-food NLP.

    Remove only standalone optional accompaniments. A required undosed cooking
    ingredient invalidates the candidate; never invent a quantity or replacement.
    """
    listed = {word for name in names for word in re.findall(r'[a-z]+', name)}
    steps = []
    for step in recipe.steps:
        text = step.casefold().strip()
        tokens = re.findall(r'[a-z]+', text)
        words = set(tokens)
        missing = any(word in words and not (aliases & listed) for word, aliases in CHECKED_EXTRAS.items())
        if missing:
            if optional_side(tokens):
                continue
            raise RecipeQualityError('unlisted_step_ingredient')
        steps.append(step)
    if not steps:
        raise RecipeQualityError('missing_preparation')
    return recipe if steps == recipe.steps else recipe.model_copy(update={'steps': steps})


def known_dose(amount):
    parts = amount.split()
    if len(parts) != 2 or parts[1] not in {'g', 'kg', 'ml', 'L', 'pcs', 'pack', 'bunch'}:
        return None
    try:
        number = float(parts[0])
    except ValueError:
        return None
    return (number, parts[1]) if math.isfinite(number) and number > 0 else None


def review_seasoning(recipe, names):
    for name, amount in zip(names, recipe.ingredientAmounts or []):
        if 'salt' in re.findall(r'[a-z]+', name):
            dose = known_dose(amount)
            if dose is None:
                # Preserve legacy display/review; the provider adapter rejects
                # ambiguous new AI amounts and cooking still requires review.
                continue
            number, unit = dose
            if unit not in {'g', 'kg'}:
                raise RecipeQualityError('unmeasured_seasoning')
            # A conservative recipe sanity bound, not a dietary recommendation.
            grams = number * (1000 if unit == 'kg' else 1)
            if grams > 10 * recipe.servings:
                raise RecipeQualityError('excessive_seasoning')


def review_toast(recipe, names):
    toast_dish = re.search(r'\btoast\b', recipe.title.casefold())
    uses_toast = any(re.search(r'\b(?:butter toast|slices? of toast|toast slices?)\b', step.casefold()) for step in recipe.steps)
    if (toast_dish or uses_toast) and not any(
        'bread' in name or 'toast' in name for name in names
    ):
        raise RecipeQualityError('missing_bread')



PROTEINS = {'chicken','turkey','duck','poultry','fish','salmon','cod','trout','tilapia','haddock'}
COOK_ACTIONS = {'cook','bake','roast','grill','fry','boil','steam','simmer','poach','broil','sear','saute','brown','microwave'}
POTATO_PREP = {'cut','slice','dice','cube','halve','quarter','boil','parboil','microwave','precook'}
ALIASES = {'potatoes':'potato','tomatoes':'tomato','eggs':'egg','olives':'olive','strawberries':'strawberry'}


def food_words(text):
    return {ALIASES.get(word,word) for word in re.findall(r'[a-z]+',text.casefold())}


def raw_words(name):
    if re.findall(r'[a-z]+',name)[:1] in [['cooked'],['precooked'],['canned'],['boiled']]:
        return set()
    return food_words(name)


def preparation_clauses(steps):
    for step in steps:
        for clause in re.split(r'[.;,]|\b(?:then|but|serve|serving)\b',step.casefold()):
            tokens = re.findall(r'[a-z]+',clause)
            if tokens[:1] == ['preheat']:
                tokens = tokens[tokens.index('and')+1:] if 'and' in tokens else []
            yield tokens


def positive_action(tokens, actions):
    for index, word in enumerate(tokens):
        previous = tokens[max(0,index-3):index]
        negative = (previous[-1:] in [['not'],['never']] or previous[-2:] == ['don','t'] or
                    previous[-3:] == ['no','need','to'])
        if word in actions and not negative:
            return True
    return False


def action_applies(recipe, names, target, actions):
    others = set().union(*(food_words(name) for name in names)) - target
    for tokens in preparation_clauses(recipe.steps):
        words = {ALIASES.get(word,word) for word in tokens}
        if positive_action(tokens, actions) and (words & target or not words & others):
            return True
    return False


def review_protein_preparation(recipe, names):
    for name in names:
        target = raw_words(name) & PROTEINS
        if target and not action_applies(recipe,names,target,COOK_ACTIONS):
            raise RecipeQualityError('missing_protein_cooking')


def review_potato_preparation(recipe, names):
    # Conservative review bound for the observed short, unprepared oven/grill
    # output, not a universal cooking-time or food-safety guarantee.
    raw_potato = any('potato' in raw_words(name) for name in names)
    if raw_potato and recipe.cookingMinutes < 20:
        roasted = action_applies(recipe,names,{'potato'},{'bake','roast','grill'})
        prepared = action_applies(recipe,names,{'potato'},POTATO_PREP)
        if roasted and not prepared:
            raise RecipeQualityError('incomplete_fast_potato_preparation')


def protein_notes(names):
    notes = []
    words = set().union(*(raw_words(name) for name in names))
    if words & {'chicken', 'turkey', 'duck', 'poultry'}:
        notes.append('Before serving poultry, use a food thermometer in the thickest part to verify at least 74 C (165 F); browning alone does not establish doneness.')
    if words & {'fish', 'salmon', 'cod', 'trout', 'tilapia', 'haddock'}:
        notes.append('Before serving fish, use a food thermometer to verify an internal temperature of at least 63 C (145 F).')
    return notes


def review_recipe(recipe):
    names = [name.casefold().strip() for name in recipe.ingredients]
    review_seasoning(recipe, names)
    recipe = review_unlisted_extras(recipe, names)
    review_toast(recipe, names)
    review_protein_preparation(recipe, names)
    review_potato_preparation(recipe, names)
    # Preserve the generated instructions and attach an explicit endpoint before
    # any serving step. Colour alone is not a poultry/fish doneness check.
    notes = [note for note in protein_notes(names) if note not in recipe.steps]
    if notes:
        steps = list(recipe.steps)
        index = next((i for i, step in enumerate(steps) if re.search(r'\bserv(e|ing)\b', step.casefold())), len(steps))
        steps[index:index] = notes
        recipe = recipe.model_copy(update={'steps': steps})
    return recipe
