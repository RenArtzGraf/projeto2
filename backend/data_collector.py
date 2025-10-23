import requests
import pandas as pd
import json
import os
from datetime import datetime
from unidecode import unidecode

class DataCollector:
    def __init__(self):
        self.data_dir = 'data'
        self.output_file = os.path.join(self.data_dir, 'crime_data.json')
        self.cvli_file_old = os.path.join(self.data_dir, 'CVLI_2025.xlsx')
        self.cvli_file_historical = os.path.join(self.data_dir, 'CVLI_2009-2024.xlsx')
        self.coords_file = os.path.join(self.data_dir, 'municipios_ce_coords.csv')
        
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
    
    def collect_data(self):
        """
        Coleta dados de criminalidade de fontes públicas
        Prioriza arquivo histórico CVLI_2009-2024.xlsx se disponível
        """
        print("Coletando dados de segurança pública...")
        
        if os.path.exists(self.cvli_file_historical):
            print(f"Lendo dados históricos do arquivo: {self.cvli_file_historical}")
            crime_data = self._process_historical_cvli_data()
        elif os.path.exists(self.cvli_file_old):
            print(f"Lendo dados do arquivo CVLI: {self.cvli_file_old}")
            crime_data = self._process_cvli_data()
        else:
            print("Arquivo CVLI não encontrado. Usando dados de exemplo...")
            crime_data = self._get_sample_data()
        
        with open(self.output_file, 'w', encoding='utf-8') as f:
            json.dump(crime_data, f, ensure_ascii=False, indent=2)
        
        print(f"Dados salvos em {self.output_file}")
        return crime_data
    
    def _process_historical_cvli_data(self):
        """
        Processa dados históricos do arquivo CVLI_2009-2024.xlsx
        Nova estrutura: Município, AIS, Natureza, Data, Hora, Dia da Semana, 
        Meio Empregado, Gênero, Idade da Vítima, Escolaridade da Vítima, Raça da Vítima
        """
        print("Processando dados históricos (2009-2024)...")
        df_cvli = pd.read_excel(self.cvli_file_historical)
        
        print(f"Total de registros: {len(df_cvli)}")
        print(f"Colunas encontradas: {df_cvli.columns.tolist()}")
        
        df_cvli['Data'] = pd.to_datetime(df_cvli['Data'], errors='coerce')
        df_cvli['Ano'] = df_cvli['Data'].dt.year
        
        coords_map = self._load_coordinates()
        
        municipalities = []
        municipality_crimes = df_cvli.groupby('Município').size().reset_index(name='total_crimes')
        
        crime_counts = municipality_crimes['total_crimes'].tolist()
        max_crimes = max(crime_counts) if crime_counts else 1
        min_crimes = min(crime_counts) if crime_counts else 0
        
        for _, row in municipality_crimes.iterrows():
            municipio = row['Município']
            municipio_normalized = self._normalize_name(municipio)
            
            coords = coords_map.get(municipio_normalized, {'lat': -5.0, 'lon': -39.5})
            
            total_crimes = int(row['total_crimes'])
            
            if max_crimes > min_crimes:
                crime_rate = int(((total_crimes - min_crimes) / (max_crimes - min_crimes)) * 100)
            else:
                crime_rate = 50
            
            df_mun = df_cvli[df_cvli['Município'] == municipio]
            
            crimes = {'CVLI': total_crimes}
            
            if 'Natureza' in df_cvli.columns:
                natureza_counts = df_mun['Natureza'].value_counts()
                for natureza, count in natureza_counts.items():
                    if pd.notna(natureza) and isinstance(natureza, str):
                        crimes[natureza] = int(count)
            
            yearly_data = {}
            if 'Ano' in df_mun.columns:
                yearly_counts = df_mun.groupby('Ano').size()
                for year, count in yearly_counts.items():
                    if pd.notna(year):
                        yearly_data[int(year)] = int(count)
            
            demographic_data = {}
            
            if 'Gênero' in df_mun.columns:
                gender_counts = df_mun['Gênero'].value_counts()
                demographic_data['genero'] = {str(k): int(v) for k, v in gender_counts.items() if pd.notna(k)}
            
            if 'Raça da Vítima' in df_mun.columns:
                race_counts = df_mun['Raça da Vítima'].value_counts()
                demographic_data['raca'] = {str(k): int(v) for k, v in race_counts.items() if pd.notna(k)}
            
            if 'Idade da Vítima' in df_mun.columns:
                age_data = df_mun['Idade da Vítima'].dropna()
                if len(age_data) > 0:
                    demographic_data['idade_media'] = float(age_data.mean())
            
            if 'Meio Empregado' in df_mun.columns:
                meio_counts = df_mun['Meio Empregado'].value_counts()
                demographic_data['meio_empregado'] = {str(k): int(v) for k, v in meio_counts.items() if pd.notna(k)}
            
            municipalities.append({
                'name': municipio,
                'lat': coords['lat'],
                'lon': coords['lon'],
                'crime_rate': crime_rate,
                'crimes': crimes,
                'yearly_data': yearly_data,
                'demographic_data': demographic_data
            })
        
        municipalities.sort(key=lambda x: x['crime_rate'], reverse=True)
        
        years_available = sorted(df_cvli['Ano'].dropna().unique().tolist())
        
        return {
            'last_update': datetime.now().isoformat(),
            'source': 'SSPDS/Supesp - Ceará (CVLI 2009-2024)',
            'municipalities': municipalities,
            'metadata': {
                'total_municipalities': len(municipalities),
                'state': 'Ceará',
                'total_cvli': int(df_cvli.shape[0]),
                'years_available': [int(y) for y in years_available],
                'year_range': f"{int(min(years_available))}-{int(max(years_available))}" if years_available else "N/A",
                'has_demographic_data': True
            }
        }
    
    def _process_cvli_data(self):
        """
        Processa dados reais do arquivo CVLI da SSPDS/Supesp (formato antigo)
        """
        df_cvli = pd.read_excel(self.cvli_file_old)
        
        coords_map = self._load_coordinates()
        
        municipality_crimes = df_cvli.groupby('Município').size().reset_index(name='total_crimes')
        
        municipality_natureza = df_cvli.groupby(['Município', 'Natureza']).size().reset_index(name='count')
        
        crime_counts = municipality_crimes['total_crimes'].tolist()
        max_crimes = max(crime_counts)
        min_crimes = min(crime_counts)
        
        municipalities = []
        
        for _, row in municipality_crimes.iterrows():
            municipio = row['Município']
            municipio_normalized = self._normalize_name(municipio)
            
            coords = coords_map.get(municipio_normalized, {'lat': -5.0, 'lon': -39.5})
            
            total_crimes = int(row['total_crimes'])
            
            if max_crimes > min_crimes:
                crime_rate = int(((total_crimes - min_crimes) / (max_crimes - min_crimes)) * 100)
            else:
                crime_rate = 50
            
            crimes = {'CVLI': total_crimes}
            
            natureza_data = municipality_natureza[municipality_natureza['Município'] == municipio]
            for _, nat_row in natureza_data.iterrows():
                natureza = nat_row['Natureza']
                count = int(nat_row['count'])
                if pd.notna(natureza) and isinstance(natureza, str):
                    crimes[natureza] = count
            
            municipalities.append({
                'name': municipio,
                'lat': coords['lat'],
                'lon': coords['lon'],
                'crime_rate': crime_rate,
                'crimes': crimes
            })
        
        municipalities.sort(key=lambda x: x['crime_rate'], reverse=True)
        
        return {
            'last_update': datetime.now().isoformat(),
            'source': 'SSPDS/Supesp - Ceará (CVLI 2025)',
            'municipalities': municipalities,
            'metadata': {
                'total_municipalities': len(municipalities),
                'state': 'Ceará',
                'total_cvli': int(df_cvli.shape[0])
            }
        }
    
    def _load_coordinates(self):
        """
        Carrega coordenadas dos municípios do Ceará
        """
        coords_map = {}
        
        if os.path.exists(self.coords_file):
            df_coords = pd.read_csv(self.coords_file)
            
            for _, row in df_coords.iterrows():
                nome_normalized = self._normalize_name(row['nome'])
                coords_map[nome_normalized] = {
                    'lat': float(row['latitude']),
                    'lon': float(row['longitude'])
                }
        
        return coords_map
    
    def _normalize_name(self, name):
        """
        Normaliza nome do município para comparação
        """
        if pd.isna(name):
            return ''
        return unidecode(str(name).strip().lower())
    
    def _get_sample_data(self):
        """
        Dados de exemplo baseados em municípios do Ceará
        Usado quando o arquivo CVLI não está disponível
        """
        municipalities = [
            {'name': 'Fortaleza', 'lat': -3.7327, 'lon': -38.5270, 'crime_rate': 85, 
             'crimes': {'CVLI': 524, 'Homicídio': 245, 'Latrocínio': 12}},
            {'name': 'Caucaia', 'lat': -3.7361, 'lon': -38.6531, 'crime_rate': 72,
             'crimes': {'CVLI': 157, 'Homicídio': 98, 'Latrocínio': 8}},
            {'name': 'Juazeiro do Norte', 'lat': -7.2139, 'lon': -39.3153, 'crime_rate': 65,
             'crimes': {'CVLI': 38, 'Homicídio': 32, 'Latrocínio': 2}},
            {'name': 'Maracanaú', 'lat': -3.8767, 'lon': -38.6256, 'crime_rate': 78,
             'crimes': {'CVLI': 112, 'Homicídio': 89, 'Latrocínio': 6}},
            {'name': 'Sobral', 'lat': -3.6861, 'lon': -40.3497, 'crime_rate': 58,
             'crimes': {'CVLI': 75, 'Homicídio': 65, 'Latrocínio': 3}},
            {'name': 'Crato', 'lat': -7.2344, 'lon': -39.4094, 'crime_rate': 52,
             'crimes': {'CVLI': 23, 'Homicídio': 20, 'Latrocínio': 1}},
            {'name': 'Itapipoca', 'lat': -3.4939, 'lon': -39.5786, 'crime_rate': 48,
             'crimes': {'CVLI': 37, 'Homicídio': 32, 'Latrocínio': 2}},
            {'name': 'Maranguape', 'lat': -3.8906, 'lon': -38.6858, 'crime_rate': 61,
             'crimes': {'CVLI': 54, 'Homicídio': 48, 'Latrocínio': 2}},
            {'name': 'Iguatu', 'lat': -6.3597, 'lon': -39.2989, 'crime_rate': 55,
             'crimes': {'CVLI': 23, 'Homicídio': 20, 'Latrocínio': 1}},
            {'name': 'Quixadá', 'lat': -4.9717, 'lon': -39.0147, 'crime_rate': 45,
             'crimes': {'CVLI': 23, 'Homicídio': 20, 'Latrocínio': 1}}
        ]
        
        return {
            'last_update': datetime.now().isoformat(),
            'source': 'SSPDS/Supesp - Ceará (Dados de Exemplo)',
            'municipalities': municipalities,
            'metadata': {
                'total_municipalities': len(municipalities),
                'state': 'Ceará'
            }
        }
    
    def fetch_from_ceara_transparente(self):
        """
        Placeholder para integração futura com API do Ceará Transparente
        """
        pass
