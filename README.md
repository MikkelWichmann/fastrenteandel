# Fastrenteandelen følger ikke længere renteforskellen

Før 2022 fulgte andelen af husholdningernes nye realkreditlån med fast rente tæt med renteforskellen mellem fast og variabel rente. Fra 2022 kan den sammenhæng ikke genfindes. Det har betydning for udstedelsen af konverterbare obligationer.

Hele analysen ligger i ét script, `analyse.py`. Det henter de nyeste tal fra Danmarks Statistiks API (tabel DNRNURI), tjekker dem, regner og laver tre figurer og en kort note som PDF.

## Kør det

```
pip install -r requirements.txt
python analyse.py
```

Det kræver kun pandas og matplotlib (begge følger med Anaconda) og en internetforbindelse. Der gemmes ingen datafil, så noten bygger altid på de nyeste tal.

## Hvad kommer ud

Alt gemmes i mappen `output/` ved siden af scriptet:

- `note.pdf`: noten, hvor alle tal i teksten kommer direkte fra data
- `figur1_laanetyper.png`, `figur2_renter.png` og `figur3_sammenhaeng.png`
- `kvartalstal.csv` med tallene bag figurerne

## Hvad scriptet gør

1. **Data:** nye lån (mio. kr.) og effektiv rente inkl. bidrag for husholdninger, opdelt på rentebinding: højst 1 år, 1-10 år og over 10 år.
2. **Kontrol:** ingen manglende tal eller måneder, og delene summer ikke til mere end totalen.
3. **Kvartaler:** månederne lægges sammen til hele kvartaler, fordi mange lån udbetales lige før en termin.
4. **Regression:** OLS af andelen med fast rente på renteforskellen, før og fra 2022. Standardfejlene beregnes både på den almindelige måde og med Newey-West, og bruddet testes som forskellen mellem de to hældninger målt i standardfejl.
5. **Noten:** figurerne og teksten sættes på A4-sider med matplotlib.

## Begrænsninger

Danmarks Statistiks tal for nye lån omfatter omlægninger og kan ikke skille dem fra egentlige nye lån. Sammenhængen er en sammenhæng og ikke en kausal effekt.
