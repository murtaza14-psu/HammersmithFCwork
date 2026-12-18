
# %% [markdown]
# ## 17. Result

# %% summary
s, r = summary()
display(s)
r2 = r.copy(); r2['report'] = r2['report'].astype(str); r2['csv'] = r2['csv'].astype(str)
r2.to_csv(MATCH / 'verification' / 'verification_results.csv', index=False, encoding='utf-8-sig')
bad = r2[~r2.ok]
print(f"{len(r2)} comparisons, {int(r2.ok.sum())} identical, {len(bad)} discrepancies  (every check is listed in verification/verification_results.csv)")
if len(bad):
    display(bad)
assert len(bad) == 0, 'discrepancies remain - see the table above'
print('RESULT: no discrepancies between the PDF report and the CSV files.')
