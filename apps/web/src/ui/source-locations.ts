type SourceLocation = { href?: string; table?: string };

const feishuBase = 'https://kocotree.feishu.cn/base/NpKMbYYRFaPFL7s9xa9cNQr9n2L';
const warehouseAsset = 'https://bi.kktree.cn/#/data_source?tableId=';

export const sourceLocations: Partial<Record<string, SourceLocation>> =
  import.meta.env.MODE === 'business-preview' && !import.meta.env.DEV ? {} : {
    daily: { href: `${feishuBase}?table=tbldBMIObdhfG2N0` },
    categories: { href: `${warehouseAsset}lbs71HBwWF`, table: 'base_wph_goods_product_category_mapping' },
    owners: { href: `${warehouseAsset}uVO4ZGH0Rl`, table: 'base_wph_goods_product_owner_mapping' },
    categories_feishu: { href: `${feishuBase}?table=tblFafL3rvlUgoOv` },
    owners_feishu: { href: `${feishuBase}?table=tblvZHJGxwvForpI` },
    sales: { href: `${warehouseAsset}lb4MFGWrtW`, table: 'ods_api_wph_barcode_offline_data_f' },
    stock: { href: `${warehouseAsset}M36DmBym0S`, table: 'dwd_inv_stock_info_f' },
    product_status: { href: `${warehouseAsset}37gLt3xDEB`, table: 'bwd_rpa_wph_goods_regular_product_detail_f' },
    return_reasons: { href: `${warehouseAsset}bawtyWyGYG`, table: 'bwd_rpa_wph_trd_product_rejection_return_detail_f' },
    replenishment: { table: '唯品补货表格.xlsx' },
  };
