"""Small, explicit checks for defects observed in real generated recipes.

This is not a general food-safety or semantic certification engine.
Thermometer endpoints: https://www.fda.gov/food/buy-store-serve-safe-food/safe-food-handling
"""
import re
import math
import unicodedata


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

# Split a new imperative after "and", but keep coordinated ingredient lists
# such as "without salt and pepper" in the same omission scope.
INSTRUCTION_BREAK = re.compile(
    r'[.;,]|\b(?:then|but)\b|\band(?=\s+(?:add|use|include|season|sprinkle|'
    r'preheat|cook|bake|roast|grill|fry|boil|steam|simmer|poach|broil|sear|saute|'
    r'microwave|cut|slice|dice|cube|halve|quarter|place|put|arrange|mix|'
    r'combine|stir|serve|with|do|never|omit|skip)\b)')


def instruction_text(text):
    # Match customary accented English actions, without changing stored steps.
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))


def omission_before(tokens):
    for index, word in enumerate(tokens):
        if word in {'without','omit','skip','avoid','never','no'}:
            return True
        if word == 'not' and tokens[index+1:index+2] not in [['forget'],['only']]:
            return True
        if word in {'don','doesn','didn','shouldn','mustn'} and tokens[index+1:index+2] == ['t']:
            if tokens[index+2:index+3] not in [['forget'],['only']]:
                return True
    return False


def omission_after(tokens):
    negative = 'not' in tokens or 'never' in tokens or any(
        word in {'isn','aren','wasn','weren'} and tokens[i+1:i+2] == ['t'] for i,word in enumerate(tokens))
    return negative and bool({'needed','required','necessary','used','added'} & set(tokens))


def required_extra(step, ingredient):
    """Distinguish explicit bounded omissions from actual ingredient use."""
    for clause in INSTRUCTION_BREAK.split(instruction_text(step)):
        tokens = re.findall(r'[a-z]+',clause)
        for index, token in enumerate(tokens):
            if token == ingredient and not omission_before(tokens[:index]) and not omission_after(tokens[index+1:index+6]):
                return True
    return False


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
        missing = any(required_extra(step, word) and not (aliases & listed) for word, aliases in CHECKED_EXTRAS.items())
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
EQUIPMENT = {'grill','microwave'}
EQUIPMENT_NOUN_PREFIX = {'the','a','an','your','our','their','my','its','this','that',
    'hot','clean','preheated','on','in','under','over','onto','into','from','with','using','of'}
EQUIPMENT_SETUP = {'coat','oil','grease','clean','wipe','preheat','prepare','heat','use'}


def food_words(text):
    return {ALIASES.get(word,word) for word in re.findall(r'[a-z]+',instruction_text(text))}


def raw_words(name):
    if re.findall(r'[a-z]+',name)[:1] in [['cooked'],['precooked'],['canned'],['boiled']]:
        return set()
    return food_words(name)


def preparation_clauses(steps):
    for step in steps:
        parts = INSTRUCTION_BREAK.split(instruction_text(step))
        for clause in (piece for part in parts for piece in re.split(r'\b(?:serve|serving)\b',part)):
            tokens = re.findall(r'[a-z]+',clause)
            if 'preheat' in tokens:
                position=tokens.index('preheat')
                if not positive_action(tokens[:position],COOK_ACTIONS | POTATO_PREP):
                    tail=tokens[position+1:]
                    tokens=tail[tail.index('and')+1:] if 'and' in tail else []
            yield tokens


def positive_action(tokens, actions):
    for index, word in enumerate(tokens):
        previous = tokens[max(0,index-3):index]
        negative = (previous[-1:] in [['not'],['never']] or previous[-2:] == ['don','t'] or
                    previous[-3:] == ['no','need','to'])
        equipment_noun = word in EQUIPMENT and (
            bool(previous) and previous[-1] in EQUIPMENT_NOUN_PREFIX or
            previous[-1:] != ['to'] and bool(set(tokens[:index]) & EQUIPMENT_SETUP))
        if word in actions and not negative and not equipment_noun:
            return True
    return False


def preparation_contexts(recipe, names):
    # A generic "Bake ..." continues the preceding named food preparation;
    # seasoning alone does not replace the food in that context.
    auxiliary = HERBS | {'salt','pepper','oil','butter','water'}
    foods = set().union(*(food_words(name) for name in names)) - auxiliary
    context = foods
    for tokens in preparation_clauses(recipe.steps):
        words = {ALIASES.get(word,word) for word in tokens}
        named = words & foods
        if named:
            context = named
        elif 'everything' in words or {'all','ingredients'} <= words:
            context = foods
        yield tokens, context


def action_applies(recipe, names, target, actions):
    for tokens, context in preparation_contexts(recipe, names):
        if positive_action(tokens, actions) and context & target:
            return True
    return False


def serves_named_food(steps, target):
    for step in steps:
        for clause in INSTRUCTION_BREAK.split(instruction_text(step)):
            tokens = re.findall(r'[a-z]+', clause)
            if positive_action(tokens, {'serve'}) and any(
                    ALIASES.get(token, token) == target and required_extra(clause, token) for token in tokens):
                return True
    return False


def review_title_herbs(recipe, listed):
    title = re.findall(r'[a-z]+', instruction_text(recipe.title))
    for index, word in enumerate(title):
        if (word in HERBS and title[index+1:index+2] != ['free'] and
                required_extra(recipe.title, word) and not (CHECKED_EXTRAS[word] & listed)):
            raise RecipeQualityError('unlisted_title_herb')


def rice_focus(tokens, previous, actual_rice):
    if 'rice' in tokens:
        return actual_rice
    if set(tokens) & {'water','pan','pot','kettle','oven','grill','microwave'}:
        return previous and 'it' in tokens
    return previous


def review_assumed_rice(recipe, names):
    if any('rice' in raw_words(name) for name in names):
        prepared = focused = False
        for tokens, context in preparation_contexts(recipe, names):
            actual_rice = required_extra(' '.join(tokens), 'rice')
            assumed = any(left in {'cooked','boiled','steamed','precooked'} and right == 'rice'
                          for left, right in zip(tokens, tokens[1:]))
            if assumed and actual_rice and not prepared:
                raise RecipeQualityError('assumed_cooked_rice')
            focused = rice_focus(tokens, focused, actual_rice)
            if focused and context & {'rice'} and positive_action(tokens, {'cook','boil','steam','simmer'}):
                prepared = True


def review_measured_oil(recipe, listed):
    if 'oil' in listed and not any(required_extra(step, token)
            for step in recipe.steps for token in ('oil','grease','greased','oiled')):
        raise RecipeQualityError('unused_measured_oil')


def review_egg_bake(recipe, names, listed):
    if 'egg' in listed and action_applies(recipe, names, {'egg'}, {'bake'}):
        assembly = COOK_ACTIONS | {'add','mix','combine','stir','layer','arrange','place','put','fold','pour'}
        preparation = recipe.model_copy(update={'steps': [
            re.split(r'\b(?:serve|serving)\b', instruction_text(step), maxsplit=1)[0] for step in recipe.steps]})
        for vegetable in ('onion','tomato'):
            if (vegetable in listed and not action_applies(preparation, names, {vegetable}, assembly)
                    and not serves_named_food(recipe.steps, vegetable)):
                raise RecipeQualityError('incomplete_egg_bake_assembly')


def review_observed_completeness(recipe, names):
    """Bounded checks from the captured 94e98ab batch, not general food NLP."""
    listed = set().union(*(food_words(name) for name in names))
    review_title_herbs(recipe, listed)
    review_assumed_rice(recipe, names)
    review_measured_oil(recipe, listed)
    review_egg_bake(recipe, names, listed)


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
    review_observed_completeness(recipe, names)
    # Preserve the generated instructions and attach an explicit endpoint before
    # any serving step. Colour alone is not a poultry/fish doneness check.
    notes = [note for note in protein_notes(names) if note not in recipe.steps]
    if notes:
        steps = list(recipe.steps)
        index = next((i for i, step in enumerate(steps) if re.search(r'\bserv(e|ing)\b', step.casefold())), len(steps))
        steps[index:index] = notes
        recipe = recipe.model_copy(update={'steps': steps})
    return recipe
