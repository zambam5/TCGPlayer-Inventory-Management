import pandas as pd

# TODO decide whether a flask app or CLI is better
# 3 years later I think this will be Django
# TODO the way files are managed will need to be updated

# -------------------------------
# Configuration / constants
# -------------------------------

# Files
TCG_PRICE_FILE = "tcg-full-magic-inventory.csv"
TCG_INVENTORY_FILE = "tcg-inventory.csv"
INVENTORY_FILE = "sell_inventory.csv"
OUTPUT_FILE = "output.csv"

# Pricing Strategy
SHIPPING_COST = 1.33
MIN_PRICE = 0.5
UNDERPRICED_FRACTION = 0.50  # move halfway toward market
OVERPRICED_FRACTION = 0.75  # move most of the way toward low listing

# Tiered Pricing Strategy not in use
VALUE_TIER_DICT = {
    (0.00, 2.00): (0.40, 0.60),  # bulk / cheap
    (2.00, 10.00): (0.50, 0.75),  # mid-value
    (10.00, float("inf")): (0.60, 0.85),  # high-value
}
# (min_price, max_price, underpriced_fraction, overpriced_fraction)
# not in current use, just thinking about it


def get_fractions(market_price: float):
    """Return underpriced and overpriced fractions based on tiers.
    Currently not in use, reserved for future dynamic strategies"""
    for (low, high), (under, over) in VALUE_TIER_DICT.items():
        if low <= market_price < high:
            return under, over
    # fallback in case of unexpected price
    return 0.50, 0.75


# -------------------------------
# Inventory processing
# -------------------------------


def clean_inventory_condition(df: pd.DataFrame) -> pd.DataFrame:
    """The locally scanned inventory stores conditions differently than
    the TCG Player seller inventory. This function corrects the local inventory
    to match the TCG formatting

    Args:
        df (pd.DataFrame): The local inventory

    Returns:
        pd.DataFrame: Local inventory cleaned up
    """
    df.loc[df["Printing"] == "Foil", "Condition"] += " Foil"
    return df


def update_tcg_inventory(
    df_tcg: pd.DataFrame, df_inventory: pd.DataFrame
) -> pd.DataFrame:
    df_inventory_cleaned = clean_inventory_condition(df_inventory)

    df_merged = pd.merge(
        df_tcg,
        df_inventory_cleaned,
        left_on="TCGplayer Id",
        right_on="SKU",
        how="inner",
        suffixes=("", "_inventory"),
    )

    df_merged["Add to Quantity"] = df_merged["Quantity"]

    # Ensure prices exist even if NaN
    df_merged = update_inventory_pricing(df_merged)  # capture returned DataFrame

    # Keep only original TCGPlayer columns
    df_final = df_merged[df_tcg.columns]

    # Apply pricing strategy
    df_final = update_tcg_pricing(df_final)  # capture returned DataFrame

    return df_final


# -------------------------------
# Purchase determination
# -------------------------------


def determine_purchase_type(row: pd.DataFrame) -> str:
    """Determine if the item meets the threshold to give credit back

    Args:
        row (pd.DataFrame): DataFrame for the card

    Returns:
        str: Purchase or Donation
    """
    try:
        x = float(row["TCG Low Price"])
    except (ValueError, TypeError):
        return "Purchase"
    if x < 2:
        return "Donation"
    else:
        return "Purchase"


def process_purchase(
    df: pd.DataFrame, write_csv: bool = True, filename: str = "purchase.csv"
) -> pd.DataFrame:
    """
    Prepare the internal inventory CSV for purchased cards.

    Args:
        df (pd.DataFrame): Larger dataframe for TCGPlayer
        write_csv (bool): If True, write purchase.csv to disk
        filename (str): Output file name if writing CSV
    Returns:
        pd.DataFrame: Prepared purchase dataframe
    """
    df_purchase = df[
        ["Product Name", "Set Name", "Condition", "TCG Low Price", "Add to Quantity"]
    ].copy()

    # Apply sale type
    df_purchase["Sale Type"] = df_purchase.apply(determine_purchase_type, axis=1)

    # Reorder columns
    df_purchase = df_purchase[
        [
            "Product Name",
            "Set Name",
            "Condition",
            "Sale Type",
            "TCG Low Price",
            "Add to Quantity",
        ]
    ]

    if write_csv:
        df_purchase.to_csv(filename, index=False)

    return df_purchase


# -------------------------------
# Pricing functions
# -------------------------------


def update_inventory_pricing(df: pd.DataFrame) -> pd.DataFrame:
    """Fallback pricing: use low price or market price if missing."""
    df["TCG Marketplace Price"] = df["TCG Low Price With Shipping"].fillna(
        df["TCG Market Price"]
    )
    df["TCG Marketplace Price"] = df["TCG Marketplace Price"].clip(lower=MIN_PRICE)
    return df


def update_tcg_pricing(df: pd.DataFrame) -> pd.DataFrame:
    """Apply pricing strategy to TCGPlayer store inventory

    Args:
        df (pd.DataFrame): TCG Player store inventory
    """
    try:
        # Iterate over each row in the dataframe
        for index, row in df.iterrows():
            low_price_with_shipping = row["TCG Low Price With Shipping"]
            market_price = row["TCG Market Price"]

            base = min(low_price_with_shipping, market_price)
            spread = abs(market_price - low_price_with_shipping)

            # the following comment block is saved for potential future use
            # Future: tiered fractions
            # under_frac, over_frac = get_fractions(market_price)
            # fraction = over_frac if low_price_with_shipping > market_price else under_frac

            fraction = (
                OVERPRICED_FRACTION
                if low_price_with_shipping > market_price
                else UNDERPRICED_FRACTION
            )

            price = max(
                MIN_PRICE,
                round(base + spread * fraction, 2) - SHIPPING_COST,
            )
            df.at[index, "TCG Marketplace Price"] = price
        return df

    except TypeError:
        # fallback: return a DataFrame even if some NaN caused issues
        return update_inventory_pricing(df)


def update_staged_pricing(df: pd.DataFrame) -> pd.DataFrame:
    return update_tcg_pricing(df)


# -------------------------------
# CLI / main execution
# -------------------------------


if __name__ == "__main__":
    t = input(
        "Are you updating inventory, updating pricing or updating staged inventory? "
    ).strip()
    if t.lower() == "inventory":
        df_tcg = pd.read_csv(TCG_PRICE_FILE, keep_default_na=False, low_memory=False)
        df_inventory = pd.read_csv(INVENTORY_FILE, keep_default_na=False)
        final_df = update_tcg_inventory(df_tcg, df_inventory)
        final_df.to_csv(OUTPUT_FILE, index=False)
        process_purchase(final_df)
    elif t.lower() == "pricing":
        df = pd.read_csv(TCG_INVENTORY_FILE)
        updated_df = update_tcg_pricing(df)
        updated_df.to_csv(OUTPUT_FILE, index=False)
    elif t.lower() == "staged":
        df = pd.read_csv(TCG_INVENTORY_FILE)
        updated_df = update_staged_pricing(df)
        updated_df.to_csv(OUTPUT_FILE, index=False)
        process_purchase(updated_df)
    else:
        print(
            'The only valid responses are "inventory", "pricing", or "staged". Please try again.'
        )
