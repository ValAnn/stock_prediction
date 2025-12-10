import streamlit as st
from datetime import date, datetime
import pandas as pd
import subprocess
import json
from urllib.parse import urlencode
from prophet import Prophet
from prophet.plot import plot_plotly
from plotly import graph_objs as go

# Конфигурация страницы
st.set_page_config(
    page_title="Stock Forecast",
    page_icon="📈",
    layout="wide"
)

# Словарь с ID акций (примеры)
stocks_dict = {
    'АФК СИСТЕМА ПАО (AFKS)': '13678',
    'ПАО Сбербанк': '13711',
    # 'Microsoft (MSFT)': '2512',
    # 'Google (GOOGL)': '6369',
    # 'Tesla (TSLA)': '13994',
    # 'S&P 500': '166',
    # 'Test Stock': '39136'  # ID из вашего примера
}

START = "2020-01-01"
TODAY = date.today().strftime("%Y-%m-%d")

st.title('📈 Stock Forecast with Investing.com API')

# Сайдбар
with st.sidebar:
    st.header("Settings")
    selected_stock_name = st.selectbox(
        'Select stock',
        list(stocks_dict.keys()),
        index=0
    )
    
    n_years = st.slider('Years of prediction', 1, 5, 2)
    period = n_years * 365

@st.cache_data
def get_stock_data(stock_id, start_date, end_date):
    """Получение данных с кэшированием"""
    try:
        url = f'https://api.investing.com/api/financialdata/historical/{stock_id}'
        params = {
            'start-date': start_date,
            'end-date': end_date,
            'time-frame': 'Daily',
            'add-missing-rows': 'false'
        }
        
        cnfg = ['curl', '-A', 'Chrome/128.0.0.0', '-H', 'domain-id: www', 
                '-G', url, '-d', urlencode(params)]
        
        result = subprocess.run(cnfg, capture_output=True, text=True, timeout=30)
        
        if result.returncode != 0:
            st.error(f"Error: {result.stderr[:200]}")
            return None
        
        # Парсим JSON
        data = json.loads(result.stdout)
        
        # Возвращаем данные из ключа 'data'
        if isinstance(data, dict) and 'data' in data:
            return data['data']
        else:
            return data
        
    except Exception as e:
        st.error(f"Error: {e}")
        return None

def create_dataframe_from_investing(data_list):
    """Создание DataFrame из данных Investing.com"""
    if not data_list:
        return None
    
    records = []
    
    for item in data_list:
        if isinstance(item, dict):
            record = {
                'Date': item.get('rowDateTimestamp') or item.get('rowDate', ''),
                'Open': float(item.get('last_openRaw', item.get('last_open', 0))),
                'High': float(item.get('last_maxRaw', item.get('last_max', 0))),
                'Low': float(item.get('last_minRaw', item.get('last_min', 0))),
                'Close': float(item.get('last_closeRaw', item.get('last_close', 0))),
                'Volume': float(item.get('volumeRaw', 0)) if item.get('volumeRaw') else 0,
                'Change %': float(item.get('change_precentRaw', item.get('change_precent', 0)))
            }
            records.append(record)
    
    if not records:
        return None
    
    df = pd.DataFrame(records)
    
    # Конвертируем дату
    try:
        df['Date'] = pd.to_datetime(df['Date'])
        if hasattr(df['Date'].dt, 'tz'):
            df['Date'] = df['Date'].dt.tz_localize(None)
    except:
        # Пробуем использовать rowDateRaw как timestamp
        try:
            timestamps = [item.get('rowDateRaw') for item in data_list]
            df['Date'] = pd.to_datetime(timestamps, unit='s')
        except:
            pass
    
    # Сортируем по дате
    if 'Date' in df.columns and hasattr(df['Date'], 'dt'):
        df = df.sort_values('Date').reset_index(drop=True)
    
    return df

# Основное приложение
selected_stock_id = stocks_dict[selected_stock_name]

st.header(f"Data for {selected_stock_name}")

# Загрузка данных
with st.spinner('Loading data...'):
    raw_data = get_stock_data(selected_stock_id, START, TODAY)
    
    if raw_data:
        # Преобразуем в DataFrame
        data = create_dataframe_from_investing(raw_data)
        
        if data is not None and not data.empty:
            st.success(f"✅ Loaded {len(data)} records")
            
            # Показать данные
            col1, col2 = st.columns([2, 1])
            
            with col1:
                st.subheader("Historical Data")
                st.dataframe(data.tail(10), use_container_width=True)
            
            with col2:
                st.subheader("Statistics")
                st.metric("Total Records", len(data))
                if 'Close' in data.columns:
                    st.metric("Latest Close", f"${data['Close'].iloc[-1]:.2f}")
                    st.metric("Average Close", f"${data['Close'].mean():.2f}")
            
            # График
            st.subheader("Price History")
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=data['Date'],
                y=data['Close'],
                mode='lines',
                name='Close Price',
                line=dict(color='blue', width=2)
            ))
            
            fig.update_layout(
                title=f'{selected_stock_name} - Closing Prices',
                xaxis_title='Date',
                yaxis_title='Price ($)',
                hovermode='x unified'
            )
            
            st.plotly_chart(fig, use_container_width=True)
            
            # Прогноз
            st.subheader("Forecast")
            
            if len(data) > 100:
                with st.spinner('Training Prophet model...'):
                    try:
                        # Подготовка данных
                        df_train = data[['Date', 'Close']].copy()
                        df_train.columns = ['ds', 'y']
                        
                        # Модель Prophet
                        model = Prophet(
                            yearly_seasonality=True,
                            weekly_seasonality=True,
                            daily_seasonality=False
                        )
                        model.fit(df_train)
                        
                        # Прогноз
                        future = model.make_future_dataframe(periods=period)
                        forecast = model.predict(future)
                        
                        # График прогноза
                        fig_forecast = plot_plotly(model, forecast)
                        st.plotly_chart(fig_forecast, use_container_width=True)
                        
                        # Компоненты
                        st.subheader("Forecast Components")
                        fig_components = model.plot_components(forecast)
                        st.pyplot(fig_components)
                        
                    except Exception as e:
                        st.error(f"Forecast error: {e}")
            else:
                st.warning("Need more data for forecasting")
        else:
            st.error("Failed to process data")
    else:
        st.error("Failed to load data")

st.markdown("---")
st.caption("Data source: Investing.com API | Forecast model: Prophet")