from dataclasses import asdict, dataclass
from datetime import datetime
import json
import os
from typing import Dict, List, Optional


@dataclass
class Prodotto:
    sku: str
    nome: str
    categoria: str
    prezzo: float  # Prezzo unitario netto (IVA esclusa)
    quantita: int
    soglia_riordino: int = 5


@dataclass
class RigaOrdine:
    sku: str
    nome: str
    quantita: int
    prezzo_unitario: float

    def totale_riga(self) -> float:
        return round(self.quantita * self.prezzo_unitario, 2)


@dataclass
class Ordine:
    id_ordine: str
    cliente: str
    righe: List[RigaOrdine]
    stato: str
    data_creazione: str
    subtotale: float
    sconto: float
    iva: float
    spedizione: float
    totale: float
    codice_sconto: Optional[str] = None


class GestoreEcommerce:
    """Gestisce catalogo, magazzino, ordini e report di un piccolo e-commerce."""

    ALIQUOTA_IVA = 0.22
    COSTO_SPEDIZIONE = 7.90
    SOGLIA_SPEDIZIONE_GRATUITA = 100.0
    STATI_VALIDI = {"in_attesa", "pagato", "spedito", "annullato"}
    CODICI_SCONTO = {
        "BENVENUTO10": 0.10,
        "PROMO20": 0.20,
    }

    def __init__(self, file_dati: str = "dati_ecommerce.json") -> None:
        self.file_dati = file_dati
        self.prodotti: Dict[str, Prodotto] = {}
        self.ordini: Dict[str, Ordine] = {}
        self._next_order_num: int = 1
        self.carica_dati()

    def carica_dati(self) -> None:
        if not os.path.exists(self.file_dati):
            self._popola_catalogo_demo()
            self.salva_dati()
            return

        with open(self.file_dati, "r", encoding="utf-8") as f:
            dati = json.load(f)

        self.prodotti = {
            sku: Prodotto(**info)
            for sku, info in dati.get("prodotti", {}).items()
        }
        self.ordini = {}
        for id_ordine, info in dati.get("ordini", {}).items():
            righe = [RigaOrdine(**r) for r in info["righe"]]
            campi = {k: v for k, v in info.items() if k != "righe"}
            self.ordini[id_ordine] = Ordine(righe=righe, **campi)

        self._next_order_num = dati.get("next_order_num", len(self.ordini) + 1)

    def salva_dati(self) -> None:
        dati = {
            "next_order_num": self._next_order_num,
            "prodotti": {k: asdict(v) for k, v in self.prodotti.items()},
            "ordini": {k: asdict(v) for k, v in self.ordini.items()},
        }
        with open(self.file_dati, "w", encoding="utf-8") as f:
            json.dump(dati, f, indent=2, ensure_ascii=False)

    def _popola_catalogo_demo(self) -> None:
        demo = [
            Prodotto("PRD-001", "Zaino Trekking 30L", "Outdoor", 49.90, 12, 4),
            Prodotto("PRD-002", "Borraccia Termica 750ml", "Outdoor", 18.50, 25, 6),
            Prodotto("PRD-003", "Tastiera Meccanica", "Elettronica", 74.00, 4, 5),
            Prodotto("PRD-004", "Lampada LED da Scrivania", "Casa", 29.90, 9, 3),
        ]
        for p in demo:
            self.prodotti[p.sku] = p

    # --- Gestione catalogo ---

    def aggiungi_prodotto(
        self,
        sku: str,
        nome: str,
        categoria: str,
        prezzo: float,
        quantita: int,
        soglia_riordino: int = 5,
    ) -> Prodotto:
        sku = sku.strip().upper()
        nome = nome.strip()
        categoria = categoria.strip()

        if not sku or not nome or not categoria:
            raise ValueError("SKU, nome e categoria sono obbligatori.")
        if sku in self.prodotti:
            raise ValueError(f"Esiste già un prodotto con SKU '{sku}'.")
        if prezzo <= 0:
            raise ValueError("Il prezzo deve essere maggiore di zero.")
        if quantita < 0 or soglia_riordino < 0:
            raise ValueError("Quantità e soglia di riordino non possono essere negative.")

        prodotto = Prodotto(
            sku=sku,
            nome=nome,
            categoria=categoria,
            prezzo=round(prezzo, 2),
            quantita=quantita,
            soglia_riordino=soglia_riordino,
        )
        self.prodotti[sku] = prodotto
        self.salva_dati()
        return prodotto

    def aggiorna_scorte(self, sku: str, variazione: int) -> Prodotto:
        sku = sku.strip().upper()
        if sku not in self.prodotti:
            raise KeyError(f"Prodotto '{sku}' non trovato.")

        prodotto = self.prodotti[sku]
        nuova_quantita = prodotto.quantita + variazione
        if nuova_quantita < 0:
            raise ValueError(
                f"Scorta insufficiente per '{sku}' (disponibili: {prodotto.quantita})."
            )
        prodotto.quantita = nuova_quantita
        self.salva_dati()
        return prodotto

    def aggiorna_prezzo(self, sku: str, nuovo_prezzo: float) -> Prodotto:
        sku = sku.strip().upper()
        if sku not in self.prodotti:
            raise KeyError(f"Prodotto '{sku}' non trovato.")
        if nuovo_prezzo <= 0:
            raise ValueError("Il prezzo deve essere maggiore di zero.")

        self.prodotti[sku].prezzo = round(nuovo_prezzo, 2)
        self.salva_dati()
        return self.prodotti[sku]

    def rimuovi_prodotto(self, sku: str) -> None:
        sku = sku.strip().upper()
        if sku not in self.prodotti:
            raise KeyError(f"Prodotto '{sku}' non trovato.")
        del self.prodotti[sku]
        self.salva_dati()

    def cerca_prodotti(self, termine: str) -> List[Prodotto]:
        termine = termine.strip().lower()
        return [
            p
            for p in self.prodotti.values()
            if termine in p.sku.lower()
            or termine in p.nome.lower()
            or termine in p.categoria.lower()
        ]

    # --- Gestione ordini ---

    def crea_ordine(
        self,
        cliente: str,
        articoli: Dict[str, int],
        codice_sconto: Optional[str] = None,
    ) -> Ordine:
        cliente = cliente.strip()
        if not cliente:
            raise ValueError("Il nome del cliente è obbligatorio.")
        if not articoli:
            raise ValueError("L'ordine deve contenere almeno un articolo.")

        codice = codice_sconto.strip().upper() if codice_sconto else None
        if codice == "":
            codice = None
        if codice is not None and codice not in self.CODICI_SCONTO:
            raise ValueError(f"Codice sconto '{codice}' non valido.")

        aggregato: Dict[str, int] = {}
        for sku_raw, qty in articoli.items():
            sku = sku_raw.strip().upper()
            if qty <= 0:
                raise ValueError(f"Quantità non valida per '{sku}': {qty}.")
            aggregato[sku] = aggregato.get(sku, 0) + qty

        # Controllo disponibilità completo prima di scalare le scorte
        for sku, qty in aggregato.items():
            if sku not in self.prodotti:
                raise KeyError(f"Prodotto '{sku}' non presente in catalogo.")
            if self.prodotti[sku].quantita < qty:
                raise ValueError(
                    f"Stock insufficiente per '{sku}' "
                    f"(richiesti: {qty}, disponibili: {self.prodotti[sku].quantita})."
                )

        righe: List[RigaOrdine] = []
        for sku, qty in aggregato.items():
            p = self.prodotti[sku]
            righe.append(
                RigaOrdine(
                    sku=p.sku,
                    nome=p.nome,
                    quantita=qty,
                    prezzo_unitario=p.prezzo,
                )
            )
            p.quantita -= qty

        subtotale = round(sum(r.totale_riga() for r in righe), 2)
        perc_sconto = self.CODICI_SCONTO[codice] if codice else 0.0
        sconto = round(subtotale * perc_sconto, 2)
        imponibile = round(subtotale - sconto, 2)
        iva = round(imponibile * self.ALIQUOTA_IVA, 2)
        spedizione = (
            0.0 if imponibile >= self.SOGLIA_SPEDIZIONE_GRATUITA else self.COSTO_SPEDIZIONE
        )
        totale = round(imponibile + iva + spedizione, 2)

        id_ordine = f"ORD-{self._next_order_num:04d}"
        self._next_order_num += 1

        ordine = Ordine(
            id_ordine=id_ordine,
            cliente=cliente,
            righe=righe,
            stato="in_attesa",
            data_creazione=datetime.now().strftime("%Y-%m-%d %H:%M"),
            subtotale=subtotale,
            sconto=sconto,
            iva=iva,
            spedizione=spedizione,
            totale=totale,
            codice_sconto=codice,
        )
        self.ordini[id_ordine] = ordine
        self.salva_dati()
        return ordine

    def aggiorna_stato_ordine(self, id_ordine: str, nuovo_stato: str) -> Ordine:
        id_ordine = id_ordine.strip().upper()
        nuovo_stato = nuovo_stato.strip().lower()
