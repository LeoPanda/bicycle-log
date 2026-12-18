import React from 'react';
import { ArrowLeft, RefreshCw } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { isActivityDetail, useItemDetail } from '../hooks/useItemDetail';
import { ErrorBanner } from '../components/ErrorBanner';
import { ElevationProfileChart } from '../components/ElevationProfileChart';
import { ItemDetailHeader } from '../components/item_detail/ItemDetailHeader';
import { TagSelectorSection } from '../components/item_detail/TagSelectorSection';
import { ItemDetailMap } from '../components/item_detail/ItemDetailMap';
import { ActivityWeatherCard } from '../components/item_detail/ActivityWeatherCard';
import { StayLogSection } from '../components/item_detail/StayLogSection';
import { ImageAddModal } from '../components/item_detail/ImageAddModal';
import { PhotoViewModal } from '../components/item_detail/PhotoViewModal';
import { PlaceEditModal } from '../components/item_detail/PlaceEditModal';
import { CategorySelectModal } from '../components/item_detail/CategorySelectModal';
import { BikeSelectModal } from '../components/item_detail/BikeSelectModal';

export const ItemDetailPage: React.FC = () => {
  const navigate = useNavigate();
  const {
    id,
    itemType,
    item,
    loading,
    errorMessage,
    fetchItemDetail,
    fetchingElevation,
    elevationError,
    fetchElevationProfile,
    fetchingWeather,
    weatherError,
    fetchWeather,
    updateActivityTagsState,
    showImageModal,
    setShowImageModal,
    selectedStayId,
    openAddImageModal,
    viewingImage,
    setViewingImage,
    showPlaceModal,
    setShowPlaceModal,
    editingStay,
    openPlaceModal,
    showCategoryModal,
    setShowCategoryModal,
    showBikeModal,
    setShowBikeModal,
    showSpots,
    setShowSpots,
    isGrayscale,
    setIsGrayscale,
    selectedElevationPoint,
    setSelectedElevationPoint,
  } = useItemDetail();

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24">
        <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
      </div>
    );
  }

  if (errorMessage) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="min-h-[44px] inline-flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200 hover:text-sky-600 dark:hover:text-sky-400 transition"
        >
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>戻る</span>
        </button>
        <ErrorBanner message={errorMessage} onRetry={fetchItemDetail} />
      </div>
    );
  }

  if (!item) {
    return (
      <div className="text-center py-12 text-slate-600 dark:text-slate-300">
        データが見つかりません
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ItemDetailHeader
        item={item}
        itemType={itemType}
        onRefresh={fetchItemDetail}
        onOpenCategoryModal={() => setShowCategoryModal(true)}
        onOpenBikeModal={() => setShowBikeModal(true)}
        onOpenPlaceModal={() => openPlaceModal()}
      />

      {itemType === 'activity' && isActivityDetail(item) && (
        <TagSelectorSection
          activityId={Number(item.id)}
          tags={item.tags ?? []}
          onTagsUpdated={updateActivityTagsState}
        />
      )}

      <ItemDetailMap
        item={item}
        itemType={itemType}
        showSpots={showSpots}
        setShowSpots={setShowSpots}
        isGrayscale={isGrayscale}
        setIsGrayscale={setIsGrayscale}
        selectedElevationPoint={selectedElevationPoint}
      />

      {itemType === 'activity' && isActivityDetail(item) && (
        <ElevationProfileChart
          profile={item.elevation_profile ?? null}
          onFetch={fetchElevationProfile}
          isFetching={fetchingElevation}
          errorMessage={elevationError}
          selectedIndex={selectedElevationPoint?.index ?? null}
          onPointSelect={setSelectedElevationPoint}
        />
      )}

      {itemType === 'activity' && isActivityDetail(item) && (
        <ActivityWeatherCard
          weather={item.weather ?? null}
          onFetch={fetchWeather}
          isFetching={fetchingWeather}
          errorMessage={weatherError}
        />
      )}

      <StayLogSection
        itemType={itemType}
        stayLogs={item.stay_logs ?? []}
        onAddImageClick={openAddImageModal}
        onViewImageClick={setViewingImage}
      />

      <ImageAddModal
        isOpen={showImageModal}
        onClose={() => setShowImageModal(false)}
        onSuccess={fetchItemDetail}
        selectedStayId={selectedStayId}
      />

      <PhotoViewModal
        image={viewingImage}
        onClose={() => setViewingImage(null)}
        onSuccess={fetchItemDetail}
      />

      <PlaceEditModal
        isOpen={showPlaceModal}
        onClose={() => setShowPlaceModal(false)}
        onSuccess={(newPlaceId) => {
          if (newPlaceId && String(newPlaceId) !== id) {
            navigate(`/items/${newPlaceId}?type=place`, { replace: true });
          } else {
            fetchItemDetail();
          }
        }}
        editingStay={editingStay}
        item={item as { id: string | number; latitude: number; longitude: number; exclude_from_analytics?: boolean }}
        itemType={itemType}
      />

      {itemType === 'place' && !isActivityDetail(item) && (
        <CategorySelectModal
          currentCategoryId={item.category_id || null}
          placeId={item.id}
          isOpen={showCategoryModal}
          onClose={() => setShowCategoryModal(false)}
          onSuccess={fetchItemDetail}
        />
      )}

      {itemType === 'activity' && isActivityDetail(item) && (
        <BikeSelectModal
          currentBikeId={item.bike_id || null}
          activityId={Number(item.id)}
          isOpen={showBikeModal}
          onClose={() => setShowBikeModal(false)}
          onSuccess={fetchItemDetail}
        />
      )}
    </div>
  );
};
