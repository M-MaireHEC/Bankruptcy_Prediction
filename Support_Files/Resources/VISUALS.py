
from IMPORTS import *
from sklearn.metrics import roc_curve, roc_auc_score, precision_recall_curve, average_precision_score
from Tools import Lazy_read
from plotly.subplots import make_subplots
from CONFIG import MAX_GAP_MONTHS, Visual_Dir
from DATA_SPLIT import Label_Sets

#Model curve colours: fixed order, one per curve (blue, orange, aqua, yellow); reference lines in grey
CURVE_COLORS:Final = ["#257de0", "#f47230", "#00b894", "#f2a600", "#8e5bd6"]
REFERENCE_GREY:Final = "#8c8c8c"


#All visuals for report

def Bankruptcy_Histogram(show:bool=False):
    df = Lazy_read()
    df = df.select("DATE","EXIT_FLAG").filter(pl.col("EXIT_FLAG").str.to_uppercase() == "BANKRUPTCY").collect()
    fig = px.histogram(df, x="DATE",nbins=56, text_auto = True)
    fig.update_layout(xaxis_title="Exit date", yaxis_title="Number of bankruptcies", title=f"Number of bankruptcies allowing a {MAX_GAP_MONTHS} months max gap")

    Save_Figure(fig, f"Bankruptcy_Histogram_{MAX_GAP_MONTHS}_max_gap", show, chart="HISTOGRAM")

def Liquidation_Histogram(show:bool=False):
    df = Lazy_read()
    df = df.select("DATE","EXIT_FLAG").filter(pl.col("EXIT_FLAG").str.to_uppercase() == "LIQUIDATION").collect()
    fig = px.histogram(df, x="DATE",nbins=56, text_auto = True)
    fig.update_layout(xaxis_title = "Exit date", yaxis_title = "Number of liquidations", title = f"Number of liquidation allowing a {MAX_GAP_MONTHS} months max gap")
    Save_Figure(fig, f"Liquidation_Histogram_{MAX_GAP_MONTHS}_max_gap", show, chart="HISTOGRAM")

#Every exit counted as a failure (OUTPUT = 1) under each label scheme (DATA_SPLIT.Label_Sets), one panel per scheme, stacked by reason
#BROAD: bankruptcy, liquidation and distress delistings | NARROW: bankruptcy and liquidation only
#Both panels share the bins and the y scale, so the bars compare directly; a reason keeps its colour in both panels
def Failure_Histogram(schemes:tuple=("BROAD", "NARROW"), show:bool=False):
    df = Lazy_read().select("DATE","EXIT_FLAG").with_columns(pl.col("EXIT_FLAG").str.to_uppercase()).collect()
    panels, order = [], []
    for scheme in schemes:
        keep, _ = Label_Sets(scheme)
        d = df.filter(pl.col("EXIT_FLAG").is_in(keep))
        panels.append(d.with_columns(pl.lit(f"{scheme.capitalize()} definition ({len(d)} exits)").alias("Definition")))
        order += [k for k in keep if k not in order]
    df = pl.concat(panels).with_columns(pl.col("EXIT_FLAG").str.replace_all("_", " ").str.to_titlecase().alias("Exit reason"))
    fig = px.histogram(df, x="DATE", color="Exit reason", facet_row="Definition", nbins=56,
                       category_orders={"Exit reason": [k.replace("_", " ").title() for k in order],
                                        "Definition": df["Definition"].unique(maintain_order=True).to_list()},
                       color_discrete_sequence=CURVE_COLORS)
    fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    fig.for_each_yaxis(lambda y: y.update(title="Number of failures"))
    fig.update_layout(xaxis_title="Exit date", barmode="stack", template="simple_white", width=1000, height=800,
                      title=f"Number of failures by definition, allowing a {MAX_GAP_MONTHS} months max gap")
    Save_Figure(fig, f"Failure_Histogram_{'_'.join(schemes)}_{MAX_GAP_MONTHS}_max_gap", show, chart="HISTOGRAM")

#Shared look of the model curves: white background, light grid, square plot on [0, 1] x [0, 1]
#legend_top: put the legend in the top-right corner (PR curves) instead of bottom-right (ROC curves)
def Curve_Layout(fig, title:str, x_title:str, y_title:str, legend_top:bool=False):
    legend = dict(x=0.98, y=0.98, xanchor="right", yanchor="top") if legend_top else dict(x=0.98, y=0.02, xanchor="right", yanchor="bottom")
    fig.update_layout(title=title, xaxis_title=x_title, yaxis_title=y_title, template="simple_white",
                      width=650, height=600, legend=dict(**legend, bgcolor="rgba(255,255,255,0.8)"),
                      hovermode="closest")
    fig.update_xaxes(range=[0, 1], showgrid=True, gridcolor="#e7e7e7", constrain="domain")
    fig.update_yaxes(range=[0, 1.01], showgrid=True, gridcolor="#e7e7e7", scaleanchor="x", scaleratio=1)

#Saved under <file type>/<chart type>/<max gap>/<horizon> (see Visual_Dir in CONFIG); horizon None stops at the max gap folder
def Save_Figure(fig, file_name:str, show:bool, chart:str, horizon:int|None=None):
    fig.show() if show else None
    fig.write_image(Visual_Dir("SVG", chart, horizon)/f"{file_name}.svg")
    fig.write_image(Visual_Dir("PNG", chart, horizon)/f"{file_name}.png", scale=2)
    fig.write_html(Visual_Dir("HTML", chart, horizon)/f"{file_name}.html")

#ROC curve: true positive rate (bankrupt firms caught) against false positive rate (healthy firms flagged)
#curves = {"label": (y_true, proba)} or (y_true, proba, dash), one line per model; dash is a plotly line style ("dash", "dot", ...), solid if left out
#The diagonal is a random guess (AUC = 0.5), drawn dotted so it is not confused with dashed model curves
#fit: optional name of the data the models were fit on (e.g. "train + valid"), added to the title and the file name
def Fit_Suffix(fit:str|None) -> tuple:
    if fit is None:
        return "", ""
    return f", fit on {fit}", "_fit_" + fit.replace(" + ", "_").replace(" ", "_")

def ROC_Curve(curves:dict, model:str, horizon:int, split:str="test", fit:str|None=None, show:bool=False):
    title_fit, file_fit = Fit_Suffix(fit)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Random guess (AUC = 0.5)",
                             line=dict(color=REFERENCE_GREY, width=1.5, dash="dot"), hoverinfo="skip"))
    for (label, (y, proba, *style)), color in zip(curves.items(), CURVE_COLORS):
        fpr, tpr, thresholds = roc_curve(y, proba)
        fig.add_trace(go.Scatter(x=fpr, y=tpr, mode="lines", name=f"{label} (AUC = {roc_auc_score(y, proba):.3f})",
                                 line=dict(color=color, width=2, dash=style[0] if style else "solid"), customdata=thresholds,
                                 hovertemplate="FPR %{x:.3f}<br>TPR %{y:.3f}<br>Threshold %{customdata:.3f}<extra>" + label + "</extra>"))
    Curve_Layout(fig, f"{model}: ROC curve, {horizon}-month horizon<br><sup>{split.capitalize()} set{title_fit}</sup>", "False positive rate", "True positive rate")
    Save_Figure(fig, f"ROC_{model.replace(' ', '_')}_{horizon}M_{split}{file_fit}", show, chart="ROC", horizon=horizon)

#Precision-recall curve: share of flagged firms that really exit (precision) against share of exits caught (recall)
#Better than ROC when positives are rare; the flat line is a random guess (precision = share of positives)
#One random-guess line per distinct test set: curves scored on the same labels share it (colour of the first such curve)
def PR_Curve(curves:dict, model:str, horizon:int, split:str="test", fit:str|None=None, show:bool=False):
    title_fit, file_fit = Fit_Suffix(fit)
    fig = go.Figure()
    bases = {}
    for (label, (y, proba, *style)), color in zip(curves.items(), CURVE_COLORS):
        precision, recall, thresholds = precision_recall_curve(y, proba)
        fig.add_trace(go.Scatter(x=recall, y=precision, mode="lines", name=f"{label} (AP = {average_precision_score(y, proba):.3f})",
                                 line=dict(color=color, width=2, shape="hv", dash=style[0] if style else "solid"), customdata=np.append(thresholds, np.nan),
                                 hovertemplate="Recall %{x:.3f}<br>Precision %{y:.3f}<br>Threshold %{customdata:.3f}<extra>" + label + "</extra>"))
        key = (len(y), int(np.sum(y)))
        if key not in bases:
            bases[key] = (float(np.mean(y)), color, label.split(",")[0])
    for base, color, name in bases.values():
        fig.add_trace(go.Scatter(x=[0, 1], y=[base, base], mode="lines", name=f"Random guess, {name} ({base:.3f})",
                                 line=dict(color=color, width=1.5, dash="dot"), hoverinfo="skip"))
    Curve_Layout(fig, f"{model}: precision-recall curve, {horizon}-month horizon<br><sup>{split.capitalize()} set{title_fit}</sup>", "Recall", "Precision", legend_top=True)
    Save_Figure(fig, f"PR_{model.replace(' ', '_')}_{horizon}M_{split}{file_fit}", show, chart="PR", horizon=horizon)


#Asinh vs winsorized ratios across horizons: test AP (left) and ROC AUC (right), one colour per feature set
#Solid = asinh ratios (main files), dashed = raw ratios winsorized (_winsor files); table = Results_Table rows of one fit, labels = {SET: legend name}
def Winsor_Comparison(table:pl.DataFrame, model:str, labels:dict, split:str="test", fit:str|None=None, show:bool=False):
    title_fit, file_fit = Fit_Suffix(fit)
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Average precision", "ROC AUC"), horizontal_spacing=0.1)
    for (set_name, label), color in zip(labels.items(), CURVE_COLORS):
        for data, dash in (("Asinh", "solid"), ("Winsorized", "dash")):
            d = table.filter((pl.col("SET") == set_name) & (pl.col("DATA") == data)).sort("HORIZON")
            for col, metric in enumerate((f"{split.upper()}_PRECISION", f"{split.upper()}_ROC"), start=1):
                fig.add_trace(go.Scatter(x=d["HORIZON"], y=d[metric], mode="lines+markers", name=f"{label}, {data.lower()}",
                                         legendgroup=f"{set_name}_{data}", showlegend=col == 1,
                                         line=dict(color=color, width=2, dash=dash), marker=dict(size=6),
                                         hovertemplate="%{x}-month horizon<br>%{y:.3f}<extra>" + f"{label}, {data.lower()}" + "</extra>"),
                              row=1, col=col)
    fig.update_layout(title=f"{model}: asinh vs winsorized ratios<br><sup>{split.capitalize()} set{title_fit}</sup>",
                      template="simple_white", width=1100, height=520, hovermode="closest",
                      legend=dict(orientation="h", x=0.5, xanchor="center", y=-0.18, yanchor="top"))
    fig.update_xaxes(title="Horizon (months)", tickmode="array", tickvals=sorted(table["HORIZON"].unique().to_list()), showgrid=True, gridcolor="#e7e7e7")
    fig.update_yaxes(showgrid=True, gridcolor="#e7e7e7")
    Save_Figure(fig, f"WINSOR_{model.replace(' ', '_')}_{split}{file_fit}", show, chart="WINSOR")

if __name__ == "__main__":
    Bankruptcy_Histogram(show=False)
    Liquidation_Histogram(show=False)
    Failure_Histogram(show=True)